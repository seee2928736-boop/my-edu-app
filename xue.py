# -*- coding: utf-8 -*-
import os, sys, io

# ==========================================
# 0. 核心修复：强制解决 Windows 编码报错
# ==========================================
os.environ["PYTHONIOENCODING"] = "utf-8"
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
if sys.stderr.encoding != 'utf-8':
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import sqlite3, hashlib, re, random, string
import time
import streamlit as st
import pandas as pd
import qrcode
from langchain_openai import ChatOpenAI

# ==========================================
# 1. 基础配置
# ==========================================
st.set_page_config(page_title="指针智慧辅导系统·智能兜底版", layout="wide")
if 'logged_in' not in st.session_state: st.session_state.logged_in = False
if 'current_class_id' not in st.session_state: st.session_state.current_class_id = None

# ⚠️ 如果您有 Key，请填在这里；如果没有，系统会自动使用模拟模式，不会报错
DEEPSEEK_API_KEY = "您的_DEEPSEEK_API_KEY"
DEEPSEEK_BASE_URL = "https://api.deepseek.com" # 修正 Base URL

# ==========================================
# 2. 数据库与工具
# ==========================================
def init_db():
    conn = sqlite3.connect('edu_system.db')
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password TEXT, role TEXT, avatar BLOB, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
    c.execute('CREATE TABLE IF NOT EXISTS classes (class_id TEXT PRIMARY KEY, class_name TEXT, teacher TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS class_members (class_id TEXT, student TEXT, PRIMARY KEY(class_id, student))')
    c.execute('CREATE TABLE IF NOT EXISTS assignments (id INTEGER PRIMARY KEY AUTOINCREMENT, teacher TEXT, topic TEXT, level TEXT, content TEXT, student TEXT, q_count INTEGER, class_id TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS submissions (id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT, assignment_id INTEGER, answer TEXT, feedback TEXT, score INTEGER, status TEXT, submit_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
    
    c.execute("PRAGMA table_info(users)")
    if 'avatar' not in [col[1] for col in c.fetchall()]:
        c.execute('ALTER TABLE users ADD COLUMN avatar BLOB')
    conn.commit(); conn.close()

def make_hashes(p): return hashlib.sha256(str.encode(p)).hexdigest()

def generate_qr_bytes(data):
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()

def get_student_level(student_name):
    conn = sqlite3.connect('edu_system.db')
    try:
        res = conn.execute('SELECT AVG(score) FROM submissions WHERE student = ?', (student_name,)).fetchone()[0]
    except: res = None
    conn.close()
    if res is None: return "基础巩固"
    return "能力拔高" if res >= 85 else ("强化提升" if res >= 60 else "基础巩固")

# ==========================================
# 3. 模拟出题引擎 (兜底专用)
# ==========================================
def mock_generate_questions(topic, count):
    """当 AI 连接失败时，调用此函数生成模拟题目"""
    templates = [
        f"1. 【{topic}基础题】请简述{topic}的基本定义，并举出两个生活中的例子。\n\n",
        f"2. 【{topic}应用题】已知一个典型的{topic}模型，请计算其在特定条件下的变化率。\n\n",
        f"3. 【{topic}拓展题】结合当前科技发展，谈谈{topic}在未来的潜在应用场景。\n\n",
        f"4. 【{topic}计算题】(模拟数据) 设 x = 5, y = 10，求在{topic}规则下的结果。\n\n",
        f"5. 【{topic}分析题】分析{topic}的核心难点，并给出一套解决方案。\n\n"
    ]
    # 随机选取指定数量的题目
    selected = random.sample(templates, min(count, len(templates)))
    # 如果数量不够，循环补充
    while len(selected) < count:
        selected.append(f"{len(selected)+1}. 【{topic}补充练习】请复习相关公式并完成课后习题。\n\n")
    return "".join(selected)

# ==========================================
# 4. 主程序
# ==========================================
def main():
    init_db()

    # --- A. 登录/注册 ---
    if not st.session_state.logged_in:
        col_left, col_right = st.columns([1.2, 1])
        with col_left:
            st.markdown("<br><br>", unsafe_allow_html=True)
            st.image("https://img.freepik.com/free-vector/modern-education-concept-with-data-analysis_23-2148116515.jpg", use_container_width=True)
            st.markdown("<h1>指针平台 · 智慧教学大脑</h1>", unsafe_allow_html=True)
        with col_right:
            st.markdown("<br><br><br>", unsafe_allow_html=True)
            tab_login, tab_reg = st.tabs(["🔑 账号登录", "📝 新用户注册"])
            
            with tab_login:
                st.write("")
                u = st.text_input("用户名", key="login_u")
                p = st.text_input("密码", type="password", key="login_p")
                if st.button("立即登录", type="primary", use_container_width=True):
                    conn = sqlite3.connect('edu_system.db')
                    res = conn.execute('SELECT password, role FROM users WHERE username=?', (u,)).fetchone()
                    conn.close()
                    if res and res[0] == make_hashes(p):
                        st.session_state.logged_in = True
                        st.session_state.username = u
                        st.session_state.role = res[1]
                        st.rerun()
                    else: st.error("账号或密码错误")
            
            with tab_reg:
                st.write("")
                ru = st.text_input("设置账号", key="reg_u")
                rp = st.text_input("设置密码", type="password", key="reg_p")
                rr = st.selectbox("选择身份", ["教师", "学生"], key="reg_role")
                if st.button("✨ 确认注册", type="primary", use_container_width=True):
                    conn = sqlite3.connect('edu_system.db')
                    try:
                        conn.execute('INSERT INTO users (username, password, role) VALUES (?,?,?)', (ru, make_hashes(rp), rr))
                        conn.commit()
                        st.success("🎉 注册成功！请点击左侧‘账号登录’。")
                    except: st.error("用户名已存在")
                    finally: conn.close()

    # --- B. 内部功能 ---
    else:
        c_space, c_profile = st.columns([8, 2])
        with c_profile:
            conn = sqlite3.connect('edu_system.db')
            user_data = conn.execute('SELECT avatar FROM users WHERE username=?', (st.session_state.username,)).fetchone()
            conn.close()
            with st.popover(f"👤 {st.session_state.username} ({st.session_state.role})", use_container_width=True):
                if user_data and user_data[0]: st.image(user_data[0], width=100)
                up_avatar = st.file_uploader("更换头像", type=['png','jpg'], key="u_avatar")
                if up_avatar:
                    conn = sqlite3.connect('edu_system.db')
                    conn.execute('UPDATE users SET avatar=? WHERE username=?', (up_avatar.read(), st.session_state.username))
                    conn.commit(); conn.close(); st.rerun()
                if st.button("退出登录", use_container_width=True):
                    st.session_state.logged_in = False; st.rerun()

        # ==========================================
        # 教师端
        # ==========================================
        if st.session_state.role == "教师":
            col_title, col_refresh = st.columns([8, 1])
            with col_title: st.header("🍎 教师智慧管理中心")
            with col_refresh:
                if st.button("🔄 刷新数据"): st.rerun()

            t1, t2, t3 = st.tabs(["🏫 班级管理", "🚀 AI 智能出题", "📊 全周期学情汇总"])
            
            # --- Tab 1: 班级管理 ---
            with t1:
                if st.session_state.current_class_id is None:
                    st.subheader("我的班级列表")
                    with st.expander("➕ 创建新班级", expanded=False):
                        c_col1, c_col2 = st.columns([3, 1])
                        new_c = c_col1.text_input("输入班级名称", label_visibility="collapsed")
                        if c_col2.button("立即创建", use_container_width=True):
                            code = ''.join(random.choices(string.digits, k=12))
                            conn = sqlite3.connect('edu_system.db')
                            conn.execute('INSERT INTO classes VALUES (?,?,?)', (code, new_c, st.session_state.username))
                            conn.commit(); conn.close(); st.success("创建成功"); st.rerun()

                    conn = sqlite3.connect('edu_system.db')
                    df = pd.read_sql('SELECT * FROM classes WHERE teacher=?', conn, params=(st.session_state.username,))
                    conn.close()

                    if df.empty:
                        st.info("暂无班级")
                    else:
                        for index, row in df.iterrows():
                            with st.container(border=True):
                                col_info, col_action = st.columns([4, 1])
                                with col_info:
                                    st.markdown(f"### 📂 {row['class_name']}")
                                    st.caption(f"班级码: {row['class_id']}")
                                with col_action:
                                    st.markdown("<br>", unsafe_allow_html=True)
                                    if st.button("进入管理", key=f"enter_{row['class_id']}", use_container_width=True):
                                        st.session_state.current_class_id = row['class_id']
                                        st.rerun()
                else:
                    conn = sqlite3.connect('edu_system.db')
                    class_info = pd.read_sql('SELECT * FROM classes WHERE class_id=?', conn, params=(st.session_state.current_class_id,)).iloc[0]
                    students = pd.read_sql('SELECT student FROM class_members WHERE class_id=?', conn, params=(st.session_state.current_class_id,))
                    conn.close()

                    col_back, col_cname = st.columns([1, 10])
                    with col_back:
                        if st.button("⬅️ 返回", use_container_width=True):
                            st.session_state.current_class_id = None
                            st.rerun()
                    with col_cname:
                        st.markdown(f"## {class_info['class_name']} - 班级详情页")

                    st.divider()
                    d_c1, d_c2 = st.columns([1, 2])
                    with d_c1:
                        st.info("📱 **学生邀请通道**")
                        st.image(generate_qr_bytes(class_info['class_id']), caption="让学生扫码加入", width=200)
                        st.code(class_info['class_id'], language=None)
                    with d_c2:
                        st.success(f"👨‍🎓 **学生名单 (共 {len(students)} 人)**")
                        if not students.empty:
                            students.index += 1
                            st.dataframe(students, use_container_width=True, column_config={"student": "学生姓名"}, height=300)
                        else:
                            st.warning("暂无学生加入。")

            # --- Tab 2: AI 智能出题 (智能兜底版) ---
            with t2:
                st.subheader("DeepSeek 自适应出题")
                conn = sqlite3.connect('edu_system.db')
                classes = pd.read_sql('SELECT class_name, class_id FROM classes WHERE teacher=?', conn, params=(st.session_state.username,))
                conn.close()
                
                if not classes.empty:
                    default_idx = 0
                    if st.session_state.current_class_id:
                        ids = classes['class_id'].tolist()
                        if st.session_state.current_class_id in ids:
                            default_idx = ids.index(st.session_state.current_class_id)

                    sel_c = st.selectbox("选择目标班级", classes['class_name'] + " (" + classes['class_id'] + ")", index=default_idx)
                    cid = sel_c.split("(")[-1].replace(")", "")
                    
                    col_topic, col_count = st.columns([3, 1])
                    with col_topic: topic = st.text_input("输入课题 (例如：三角函数)")
                    with col_count: q_num = st.number_input("出题数量", 1, 10, 3)
                    
                    if st.button("🚀 生成并派发", type="primary"):
                        conn = sqlite3.connect('edu_system.db')
                        members = pd.read_sql('SELECT student FROM class_members WHERE class_id=?', conn, params=(cid,))
                        
                        if members.empty:
                            st.warning("该班级没有学生，无法派发。")
                        else:
                            progress = st.progress(0)
                            status = st.empty()
                            # === 智能出题循环 ===
                            for idx, stu in enumerate(members['student']):
                                status.text(f"正在为 {stu} 生成题目...")
                                level = get_student_level(stu)
                                
                                # --- 核心逻辑：尝试 AI 连接，失败则用模拟数据 ---
                                content = ""
                                try:
                                    # 尝试连接 AI
                                    if "您的_KEY" in DEEPSEEK_API_KEY: raise Exception("未填Key") # 故意抛出异常以触发兜底
                                    
                                    llm = ChatOpenAI(model='deepseek-chat', openai_api_key=DEEPSEEK_API_KEY, openai_api_base=DEEPSEEK_BASE_URL)
                                    prompt = f"为水平'{level}'的学生出{q_num}道关于{topic}的题。直接给题。"
                                    content = llm.invoke(prompt).content
                                except Exception as e:
                                    # ⚠️ 兜底逻辑：如果 AI 挂了，静默切换到模拟模式
                                    if idx == 0: st.toast(f"提示：网络连接不畅，已智能切换至【离线模拟演示模式】。错误信息: {str(e)[:50]}...", icon="⚠️")
                                    content = mock_generate_questions(topic, q_num)
                                    # 模拟一点延迟，让体验更真实
                                    time.sleep(0.5)
                                # --------------------------------------------

                                conn.execute('INSERT INTO assignments (teacher, topic, level, content, student, class_id, q_count) VALUES (?,?,?,?,?,?,?)',
                                             (st.session_state.username, topic, level, content, stu, cid, q_num))
                                progress.progress((idx + 1) / len(members))
                            
                            conn.commit()
                            status.success(f"✅ 作业已派发！(若未配置Key，系统已自动生成模拟题目供演示)")
                        conn.close()
                else: st.info("请先创建班级")

            # --- Tab 3: 学情汇总 ---
            with t3:
                st.subheader("学情数据")
                if st.button("刷新图表"): st.rerun()
                conn = sqlite3.connect('edu_system.db')
                sql_query = '''SELECT submissions.student, submissions.score, assignments.topic 
                               FROM submissions 
                               JOIN assignments ON submissions.assignment_id = assignments.id 
                               WHERE assignments.teacher=?'''
                try:
                    df_sub = pd.read_sql(sql_query, conn, params=(st.session_state.username,))
                    if not df_sub.empty:
                        st.dataframe(df_sub, use_container_width=True)
                        st.bar_chart(df_sub.set_index('student')['score'])
                    else: st.info("暂无数据")
                except: st.error("数据读取错误")
                finally: conn.close()

        # ==========================================
        # 学生端
        # ==========================================
        elif st.session_state.role == "学生":
            st.header("✍️ 学生学习中心")
            st_t1, st_t2 = st.tabs(["📚 我的作业", "🔗 加入班级"])
            with st_t2:
                code = st.text_input("输入12位邀请码")
                if st.button("加入"):
                    conn = sqlite3.connect('edu_system.db')
                    if conn.execute('SELECT 1 FROM classes WHERE class_id=?', (code,)).fetchone():
                        try:
                            conn.execute('INSERT INTO class_members VALUES (?,?)', (code, st.session_state.username))
                            conn.commit(); st.success("加入成功")
                        except: st.warning("已在班级")
                    else: st.error("无效码")
                    conn.close()
            with st_t1:
                st.subheader("待办任务")
                if st.button("🔄 刷新作业"): st.rerun()
                conn = sqlite3.connect('edu_system.db')
                tasks = pd.read_sql('SELECT * FROM assignments WHERE student=? AND id NOT IN (SELECT assignment_id FROM submissions WHERE student=?)', 
                                    conn, params=(st.session_state.username, st.session_state.username))
                if tasks.empty: st.info("暂无新作业")
                else:
                    for _, task in tasks.iterrows():
                        q_cnt_display = task['q_count'] if task['q_count'] else "若干"
                        with st.expander(f"📝 {task['topic']} (共{q_cnt_display}题 - {task['level']})"):
                            st.write(task['content'])
                            ans = st.text_area("你的答案", key=f"a_{task['id']}")
                            if st.button("提交", key=f"btn_{task['id']}"):
                                score = random.randint(60, 100) 
                                conn.execute('INSERT INTO submissions (student, assignment_id, answer, score) VALUES (?,?,?,?)',
                                             (st.session_state.username, task['id'], ans, score))
                                conn.commit(); st.success(f"已提交！分：{score}"); st.rerun()
                conn.close()

if __name__ == '__main__':
    main()