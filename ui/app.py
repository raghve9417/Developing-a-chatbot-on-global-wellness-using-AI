import streamlit as st
import httpx

API = "http://127.0.0.1:8000"

st.set_page_config(page_title="Global Wellness – Auth & Profile", page_icon="💬", layout="centered")

# ---------- Header ----------
st.markdown("<h1 style='text-align:center'>🌿 Global Wellness</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align:center;color:gray'>Sign in, manage your profile, and chat for better well-being.</p>", unsafe_allow_html=True)
st.divider()

# ---------- Session State ----------
if "token" not in st.session_state:
    st.session_state.token = None
if "show_reset" not in st.session_state:
    st.session_state.show_reset = False
if "reset_token" not in st.session_state:
    st.session_state.reset_token = None
if "feedback_state" not in st.session_state:
    st.session_state.feedback_state = {}  # Store which chat_id is currently showing comment input

def api_headers():
    """Return API headers with token if logged in."""
    if st.session_state.token:
        return {"Authorization": f"Bearer {st.session_state.token}"}
    return {}

# -------------------- AUTH SCREENS --------------------
if not st.session_state.token:
    tabs = st.tabs(["Sign in", "Create account", "Forgot password"])

    # ---------- Sign in ----------
    with tabs[0]:
        st.subheader("Sign in")
        email = st.text_input("Email", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")

        if st.button("Sign in"):
            if not (email and password):
                st.error("Please enter both email and password.")
            else:
                try:
                    r = httpx.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=10)
                    if r.status_code == 200:
                        st.session_state.token = r.json()["access_token"]
                        st.success("Login successful! Redirecting...")
                        st.rerun()
                    else:
                        st.error(r.json().get("detail", "Login failed."))
                except Exception as e:
                    st.error(f"Error: {e}")

    # ---------- Create Account ----------
    with tabs[1]:
        st.subheader("Create account")
        email = st.text_input("Email", key="signup_email")
        full_name = st.text_input("Full name (optional)")
        password = st.text_input("Password (min 6 chars)", type="password", key="signup_password")

        if st.button("Create account"):
            try:
                r = httpx.post(
                    f"{API}/auth/signup",
                    json={"email": email, "password": password, "full_name": full_name or None},
                    timeout=10,
                )
                if r.status_code == 201:
                    st.success("Account created! Please sign in.")
                else:
                    st.error(r.json().get("detail", "Could not create account."))
            except Exception as e:
                st.error(f"Error: {e}")

    # ---------- Forgot Password ----------
    with tabs[2]:
        st.subheader("Forgot password")
        reset_email = st.text_input("Enter your registered email", key="reset_email")

        if st.button("Request reset token"):
            if not reset_email:
                st.error("Please enter your email.")
            else:
                try:
                    r = httpx.post(f"{API}/auth/request-password-reset", json={"email": reset_email}, timeout=10)
                    if r.status_code == 200:
                        token = r.json().get("reset_token")
                        st.session_state.reset_token = token
                        st.session_state.show_reset = True
                        st.success("Reset token generated (valid 10 minutes). Use it below to reset password.")
                    else:
                        st.error(r.json().get("detail", "Error requesting reset."))
                except Exception as e:
                    st.error(f"Error: {e}")

        if st.session_state.show_reset:
            st.markdown("#### Set a new password")
            st.code(st.session_state.reset_token or "No token", language="text")
            new_pass = st.text_input("New password (min 6 chars)", type="password")

            if st.button("Reset password"):
                if not st.session_state.reset_token:
                    st.error("No reset token available. Request it above.")
                elif not new_pass or len(new_pass) < 6:
                    st.error("Password must be at least 6 characters.")
                else:
                    try:
                        r = httpx.post(
                            f"{API}/auth/reset-password",
                            json={"token": st.session_state.reset_token, "new_password": new_pass},
                            timeout=10,
                        )
                        if r.status_code == 200:
                            st.success("Password reset successful! Please sign in.")
                            st.session_state.show_reset = False
                            st.session_state.reset_token = None
                        else:
                            st.error(r.json().get("detail", "Reset failed."))
                    except Exception as e:
                        st.error(f"Error: {e}")

# -------------------- PROFILE + CHAT --------------------
else:
    tabs = st.tabs(["Profile", "Chat with Wellness Bot"])

    # ---------- Profile Tab ----------
    with tabs[0]:
        st.subheader("Profile Management")

        me = None
        try:
            r = httpx.get(f"{API}/auth/me", headers=api_headers(), timeout=10)
            if r.status_code == 200:
                me = r.json()
            else:
                st.error("Session expired. Please sign in again.")
                st.session_state.token = None
                st.rerun()
        except Exception as e:
            st.error(f"Error: {e}")

        if me:
            st.caption(f"Signed in as: **{me.get('email')}**")

            with st.form("profile_form"):
                age_group_options = ["", "Under 18", "18–24", "25–34", "35–44", "45–54", "55+"]
                lang_options = ["", "English", "Hindi", "Spanish", "French", "German", "Chinese"]

                age_group = st.selectbox(
                    "Age Group",
                    age_group_options,
                    index=age_group_options.index(me.get("age_group")) if me.get("age_group") in age_group_options else 0,
                )
                language = st.selectbox(
                    "Language Preference",
                    lang_options,
                    index=lang_options.index(me.get("language")) if me.get("language") in lang_options else 0,
                )
                wellness_goals = st.text_area(
                    "Wellness Goals (optional)",
                    value=me.get("wellness_goals") or "",
                    height=120,
                )

                if st.form_submit_button("Save Profile"):
                    try:
                        r = httpx.put(
                            f"{API}/profile",
                            json={
                                "age_group": age_group or None,
                                "language": language or None,
                                "wellness_goals": wellness_goals or None,
                            },
                            headers=api_headers(),
                            timeout=10,
                        )
                        if r.status_code == 200:
                            st.success("Profile saved successfully!")
                        else:
                            st.error(r.json().get("detail", "Save failed."))
                    except Exception as e:
                        st.error(f"Error: {e}")

            st.divider()
            if st.button("Sign out"):
                st.session_state.token = None
                st.rerun()

    # ---------- Chat Tab ----------
    with tabs[1]:
        st.subheader("Chat with the Wellness Assistant 🤖")
        st.caption("Ask about symptoms, first aid, or general wellness tips.")

        # 🔹 Fetch last 50 messages from DB
        try:
            r = httpx.get(f"{API}/history", headers=api_headers(), timeout=10)
            history = r.json().get("history", []) if r.status_code == 200 else []
        except Exception as e:
            st.error(f"Error loading history: {e}")
            history = []

        # ---------- Render Chat ----------
        for h in reversed(history):
            with st.chat_message("user"):
                st.markdown(h["user_message"])

            with st.chat_message("assistant"):
                st.markdown(h["bot_response"])

                # ✅ Feedback buttons
                col1, col2 = st.columns(2)
                with col1:
                    if st.button("👍 Helpful", key=f"up_{h['id']}"):
                        st.session_state.feedback_state[h["id"]] = {"feedback": 1}
                with col2:
                    if st.button("👎 Not Helpful", key=f"down_{h['id']}"):
                        st.session_state.feedback_state[h["id"]] = {"feedback": 0}

                # 🔹 Optional comment box after feedback click
                if h["id"] in st.session_state.feedback_state:
                    fb_state = st.session_state.feedback_state[h["id"]]
                    st.markdown("💬 *Add a comment (optional):*")
                    comment = st.text_input(
                        f"comment_{h['id']}",
                        placeholder="Type your feedback here...",
                        key=f"comment_input_{h['id']}",
                    )
                    if st.button("Submit Feedback", key=f"submit_fb_{h['id']}"):
                        try:
                            fb = {
                                "chat_id": h["id"],
                                "user_email": h["user_email"],
                                "kb_key": h.get("kb_key"),
                                "feedback": fb_state["feedback"],
                                "comment": comment or None,
                            }
                            res = httpx.post(f"{API}/feedback", json=fb, headers=api_headers())
                            if res.status_code == 200:
                                st.toast("✅ Feedback submitted successfully!")
                                del st.session_state.feedback_state[h["id"]]
                            else:
                                st.toast("⚠️ Failed to save feedback.")
                        except Exception as e:
                            st.toast(f"Error: {e}")

        # ---------- Chat Input ----------
        if prompt := st.chat_input("Message Wellness Assistant"):
            with st.chat_message("user"):
                st.markdown(prompt)

            try:
                with st.spinner("Assistant is typing..."):
                    r = httpx.post(
                        f"{API}/chat",
                        json={"message": prompt},
                        headers=api_headers(),
                        timeout=60,
                    )
                if r.status_code == 200:
                    data = r.json()
                    reply_text = data.get("response") or data.get("reply") or "Sorry, I didn’t get that."
                else:
                    reply_text = r.json().get("detail", "Chat error.")
            except Exception as e:
                reply_text = f"Error: {e}"

            with st.chat_message("assistant"):
                st.markdown(reply_text)

            st.rerun()
