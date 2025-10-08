# ui/admin_dashboard.py
import streamlit as st
import httpx
import json
import pandas as pd
import plotly.express as px
from pathlib import Path

# ---------------- CONFIG ----------------
API = "http://127.0.0.1:8000"
KB_PATH = Path("app/health_kb.json")

st.set_page_config(page_title="Admin Dashboard – Global Wellness", layout="wide")

# ---------------- ADMIN LOGIN PROTECTION ----------------
if "admin_logged_in" not in st.session_state:
    st.session_state.admin_logged_in = False

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "Admin@123"

if not st.session_state.admin_logged_in:
    # 🧭 Centered Login Page UI
    st.markdown(
        """
        <div style='text-align:center; margin-top: 100px;'>
            <h1 style='color:#2E8B57;'>🌿 Global Wellness Chatbot</h1>
            <h3 style='color:gray;'>Administrator Dashboard Login</h3>
            <p style='font-size:16px; color:#555;'>Secure access to chatbot analytics and knowledge base management.</p>
        </div>
        """,
        unsafe_allow_html=True
    )

    st.markdown("<br>", unsafe_allow_html=True)

    with st.form("admin_login_form"):
        st.markdown("### Admin Login")
        username = st.text_input("Username", placeholder="Enter admin username")
        password = st.text_input("Password", type="password", placeholder="Enter password")
        login_btn = st.form_submit_button("Login")

        if login_btn:
            if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
                st.session_state.admin_logged_in = True
                st.success("✅ Login successful! Redirecting...")
                st.rerun()
            else:
                st.error("❌ Invalid username or password.")

    st.stop()

# ---------------- LOGOUT BUTTON ----------------
# place logout button in top-right
_logout_col1, logout_col2 = st.columns([0.9, 0.1])
with logout_col2:
    if st.button("Logout"):
        st.session_state.admin_logged_in = False
        st.success("✅ Logged out successfully!")
        st.rerun()

# ---------------- DASHBOARD CONTENT ----------------
st.title("🧭 Admin Dashboard – Global Wellness Chatbot")

tabs = st.tabs(["Feedback Analytics", "Failed Queries", "Knowledge Base Management"])

# ---------------- FEEDBACK ANALYTICS TAB ----------------
with tabs[0]:
    st.header("📊 Feedback Analytics")

    try:
        r = httpx.get(f"{API}/admin/feedback-stats", timeout=10)
        payload = r.json()
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
    except Exception as e:
        st.error(f"Error fetching stats: {e}")
        data = {}

    # Keep backward-compatible totals if provided by backend, else default to 0
    total_positive = int(data.get("total_positive", 0))
    total_negative = int(data.get("total_negative", 0))
    total_all = total_positive + total_negative

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("👍 Positive Feedback", total_positive)
    with col2:
        st.metric("👎 Negative Feedback", total_negative)
    with col3:
        st.metric("🧮 Total Responses", total_all)

    # Pie chart
    if total_all > 0:
        df_pie = pd.DataFrame({
            "Feedback": ["Positive 👍", "Negative 👎"],
            "Count": [total_positive, total_negative]
        })
        fig_pie = px.pie(
            df_pie,
            names="Feedback",
            values="Count",
            title="Overall Feedback Distribution",
            color="Feedback",
            color_discrete_map={"Positive 👍": "green", "Negative 👎": "red"}
        )
        st.plotly_chart(fig_pie, use_container_width=True)
    else:
        st.info("No feedback yet. Pie chart will appear when feedback is received.")

    # Daily trend (optional)
    if data.get("daily"):
        df_daily = pd.DataFrame(data["daily"])
        if not df_daily.empty:
            # ensure day column is parsed as string/date where appropriate
            fig_line = px.line(df_daily, x="day", y="positive", title="Positive Feedback Over Time", markers=True)
            st.plotly_chart(fig_line, use_container_width=True)

    # Optional: KB-wise stats if available
    if data.get("by_kb"):
        df_kb = pd.DataFrame(data["by_kb"])
        if not df_kb.empty:
            st.subheader("Top KB Entries by Feedback Volume")
            st.dataframe(df_kb, use_container_width=True)
            fig2 = px.bar(df_kb, x="kb_key", y="pct_positive", title="Positive Feedback % per KB Entry")
            st.plotly_chart(fig2, use_container_width=True)

# ---------------- FAILED QUERIES TAB ----------------
with tabs[1]:
    st.header("❌ Failed Queries (No KB Match)")

    try:
        r = httpx.get(f"{API}/admin/failed-queries", timeout=10)
        payload = r.json()
        data_f = payload.get("data", []) if isinstance(payload, dict) else []
    except Exception as e:
        st.error(f"Error fetching failed queries: {e}")
        data_f = []

    if data_f:
        df = pd.DataFrame(data_f)
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No failed queries found — excellent coverage!")

# ---------------- KNOWLEDGE BASE MANAGEMENT TAB ----------------
with tabs[2]:
    st.header("📚 Knowledge Base Management")

    if not KB_PATH.exists():
        st.error("⚠️ health_kb.json not found in app/ directory.")
        st.stop()

    with open(KB_PATH, "r", encoding="utf-8") as f:
        kb_data = json.load(f)

    st.success(f"✅ Loaded {len(kb_data)} KB entries successfully.")

    # Display entries
    st.subheader("🩺 Current Knowledge Base Entries")
    kb_df = pd.DataFrame(kb_data)
    if not kb_df.empty:
        cols_to_show = [c for c in ["condition_en", "condition_hi", "response_en", "response_hi"] if c in kb_df.columns]
        st.dataframe(kb_df[cols_to_show], use_container_width=True)
    else:
        st.info("KB is empty — please add new entries.")

    st.divider()

    # ---------------- ADD NEW ENTRY ----------------
    st.subheader("➕ Add a New Entry")
    with st.form("add_entry_form"):
        condition_en = st.text_input("Condition (English)")
        condition_hi = st.text_input("Condition (Hindi)")
        response_en = st.text_area("Response (English)")
        response_hi = st.text_area("Response (Hindi)")
        description_en = st.text_area("Description (English)")
        description_hi = st.text_area("Description (Hindi)")
        symptoms_en = st.text_input("Symptoms (comma-separated English)")
        symptoms_hi = st.text_input("Symptoms (comma-separated Hindi)")
        first_aid_en = st.text_area("First Aid (English)")
        first_aid_hi = st.text_area("First Aid (Hindi)")
        prevention_en = st.text_area("Prevention (English)")
        prevention_hi = st.text_area("Prevention (Hindi)")

        if st.form_submit_button("Add Entry"):
            new_entry = {
                "condition_en": condition_en,
                "condition_hi": condition_hi,
                "response_en": response_en,
                "response_hi": response_hi,
                "description_en": description_en,
                "description_hi": description_hi,
                "symptoms_en": [s.strip() for s in symptoms_en.split(",") if s.strip()],
                "symptoms_hi": [s.strip() for s in symptoms_hi.split(",") if s.strip()],
                "first_aid_en": first_aid_en,
                "first_aid_hi": first_aid_hi,
                "prevention_en": prevention_en,
                "prevention_hi": prevention_hi,
            }
            kb_data.append(new_entry)
            with open(KB_PATH, "w", encoding="utf-8") as f:
                json.dump(kb_data, f, ensure_ascii=False, indent=2)

            # ✅ Reload KB
            try:
                httpx.post(f"{API}/admin/reload-kb", timeout=10)
                st.success(f"✅ Added new entry: {condition_en} (KB reloaded!)")
            except Exception as e:
                st.warning(f"Entry added but KB reload failed: {e}")
            st.rerun()

    st.divider()

    # ---------------- EDIT ENTRY ----------------
    st.subheader("✏️ Edit an Existing Entry")
    options = [item.get("condition_en") or item.get("condition_hi") for item in kb_data]
    entry_to_edit = st.selectbox("Select condition to edit", options=options, index=0 if options else None)

    if entry_to_edit:
        entry = next((e for e in kb_data if (e.get("condition_en") == entry_to_edit or e.get("condition_hi") == entry_to_edit)), None)
        if entry:
            with st.form("edit_entry_form"):
                entry["response_en"] = st.text_area("Response (English)", value=entry.get("response_en", ""))
                entry["response_hi"] = st.text_area("Response (Hindi)", value=entry.get("response_hi", ""))
                entry["description_en"] = st.text_area("Description (English)", value=entry.get("description_en", ""))
                entry["description_hi"] = st.text_area("Description (Hindi)", value=entry.get("description_hi", ""))
                entry["first_aid_en"] = st.text_area("First Aid (English)", value=entry.get("first_aid_en", ""))
                entry["first_aid_hi"] = st.text_area("First Aid (Hindi)", value=entry.get("first_aid_hi", ""))
                entry["prevention_en"] = st.text_area("Prevention (English)", value=entry.get("prevention_en", ""))
                entry["prevention_hi"] = st.text_area("Prevention (Hindi)", value=entry.get("prevention_hi", ""))

                if st.form_submit_button("Save Changes"):
                    with open(KB_PATH, "w", encoding="utf-8") as f:
                        json.dump(kb_data, f, ensure_ascii=False, indent=2)

                    try:
                        httpx.post(f"{API}/admin/reload-kb", timeout=10)
                        st.success(f"✅ Updated entry for: {entry_to_edit} (KB reloaded!)")
                    except Exception as e:
                        st.warning(f"Changes saved but KB reload failed: {e}")
                    st.rerun()

    st.divider()

    # ---------------- DELETE ENTRY ----------------
    st.subheader("🗑️ Delete an Entry")
    entry_to_delete = st.selectbox("Select condition to delete", options=options, index=0 if options else None)
    if st.button("Delete Selected Entry") and entry_to_delete:
        kb_data = [e for e in kb_data if (e.get("condition_en") != entry_to_delete and e.get("condition_hi") != entry_to_delete)]
        with open(KB_PATH, "w", encoding="utf-8") as f:
            json.dump(kb_data, f, ensure_ascii=False, indent=2)

        try:
            httpx.post(f"{API}/admin/reload-kb", timeout=10)
            st.warning(f"❌ Deleted entry: {entry_to_delete} (KB reloaded!)")
        except Exception as e:
            st.warning(f"Deleted entry but KB reload failed: {e}")
        st.rerun()
