import os
import io
import csv
import tempfile
from datetime import datetime

import streamlit as st
from deep_translator import GoogleTranslator
from gtts import gTTS
from duckduckgo_search import DDGS
from supabase import create_client, Client

try:
    from openai import OpenAI
except Exception:
    OpenAI = None

st.set_page_config(page_title="NaijaLingua AI", page_icon="🌍", layout="wide")

LANGUAGES = {
    "English": "en", "Hausa": "ha", "Yoruba": "yo", "Igbo": "ig",
    "French": "fr", "Arabic": "ar", "Spanish": "es", "Portuguese": "pt",
    "German": "de", "Chinese (Simplified)": "zh-CN", "Swahili": "sw",
    "Hindi": "hi", "Italian": "it", "Japanese": "ja", "Korean": "ko",
    "Russian": "ru", "Turkish": "tr", "Dutch": "nl", "Polish": "pl",
    "Thai": "th", "Vietnamese": "vi",
}

def secret(name, default=""):
    try:
        return st.secrets.get(name, default) or os.getenv(name, default)
    except Exception:
        return os.getenv(name, default)

def get_api_key():
    return secret("OPENAI_API_KEY")

def openai_client():
    key = get_api_key()
    return OpenAI(api_key=key) if key and OpenAI else None

def supabase_client() -> Client:
    # Keep the Supabase client inside this user's Streamlit session, never in a
    # process-wide cache: Supabase clients hold auth state and must not be shared.
    if "supabase_client_instance" in st.session_state:
        return st.session_state["supabase_client_instance"]
    url = secret("SUPABASE_URL")
    key = secret("SUPABASE_ANON_KEY")
    if not url or not key:
        return None
    client = create_client(url, key)
    st.session_state["supabase_client_instance"] = client
    return client

def auth_screen():
    st.markdown("""
    <style>
    .auth-card {max-width:560px; margin:2rem auto; padding:1.4rem; border:1px solid #dbe5e1; border-radius:18px;}
    .main-header {padding:1.2rem 1.4rem; border-radius:18px; background:linear-gradient(115deg,#102b27,#174d43); color:white; margin-bottom:1rem;}
    .main-header h1 {color:white; margin:0;}
    .main-header p {color:#d8eee7; margin:.35rem 0 0 0;}
    </style>
    <div class="main-header">
      <h1>🌍 NaijaLingua AI</h1>
      <p>Your language bridge for Nigeria and the world</p>
    </div>
    """, unsafe_allow_html=True)
    st.title("Welcome")
    st.write("Sign in or create a free account to use NaijaLingua AI and keep your saved corrections linked to your account.")
    client = supabase_client()
    if client is None:
        st.error("Account service is not configured yet. The app owner must add SUPABASE_URL and SUPABASE_ANON_KEY in Streamlit Secrets.")
        st.code('SUPABASE_URL = "https://YOUR-PROJECT.supabase.co"\nSUPABASE_ANON_KEY = "YOUR-SUPABASE-ANON-KEY"', language="toml")
        st.info("Then run the database SQL from `supabase_setup.sql` in the Supabase SQL Editor.")
        st.stop()

    mode = st.radio("Account", ["Sign in", "Create account"], horizontal=True)
    with st.form("auth_form", clear_on_submit=False):
        email = st.text_input("Email address", placeholder="you@example.com")
        password = st.text_input("Password", type="password", help="Use at least 8 characters.")
        confirm = ""
        if mode == "Create account":
            confirm = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button(mode, type="primary", use_container_width=True)
    if submitted:
        if not email.strip() or not password:
            st.error("Enter your email address and password.")
        elif mode == "Create account" and len(password) < 8:
            st.error("Choose a password with at least 8 characters.")
        elif mode == "Create account" and password != confirm:
            st.error("The passwords do not match.")
        else:
            try:
                with st.spinner("Checking your account…"):
                    if mode == "Sign in":
                        response = client.auth.sign_in_with_password({"email": email.strip(), "password": password})
                    else:
                        response = client.auth.sign_up({"email": email.strip(), "password": password})
                user = getattr(response, "user", None)
                session = getattr(response, "session", None)
                if user and session:
                    st.session_state["auth_user"] = {"id": user.id, "email": user.email}
                    st.session_state["supabase_session"] = session
                    st.rerun()
                elif mode == "Create account" and user:
                    st.success("Account created. Check your email for the confirmation link, then return here and sign in.")
                else:
                    st.error("We could not complete that account action. Please check your details and try again.")
            except Exception as e:
                st.error(f"Account error: {e}")
    st.caption("Your account is private. Your saved corrections are stored under your account and are not used to train a shared model.")

def translate_text(text, source, target):
    if source == target:
        return text
    return GoogleTranslator(source=source, target=target).translate(text)

def make_speech(text, lang_code):
    audio = io.BytesIO()
    gTTS(text=text, lang=lang_code).write_to_fp(audio)
    audio.seek(0)
    return audio

def transcribe_audio(uploaded_audio, language_name):
    client = openai_client()
    if not client:
        raise RuntimeError("Voice transcription needs an OpenAI API key. Add OPENAI_API_KEY in Streamlit Secrets.")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(uploaded_audio.getvalue())
        path = tmp.name
    try:
        with open(path, "rb") as f:
            result = client.audio.transcriptions.create(
                model="whisper-1", file=f,
                prompt=f"The speaker may be speaking {language_name}."
            )
        return result.text
    finally:
        try:
            os.remove(path)
        except OSError:
            pass

def research_web(query, max_results=5):
    with DDGS() as ddgs:
        return list(ddgs.text(query, max_results=max_results))

def summarize_research(query, results):
    client = openai_client()
    if not client:
        return None
    compact = "\n\n".join(
        f"Title: {r.get('title','')}\nURL: {r.get('href','')}\nSnippet: {r.get('body','')}"
        for r in results
    )
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are NaijaLingua AI, a careful research assistant. Summarize search results, distinguish sourced facts from uncertainty, and cite URLs inline. Do not invent sources."},
            {"role": "user", "content": f"Research question: {query}\n\nSearch results:\n{compact}\n\nGive a concise, useful answer and list the sources used."}
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content

def save_correction(client, user_id, original, suggested, language):
    record = {
        "user_id": user_id,
        "language": language,
        "original": original,
        "suggested": suggested,
    }
    client.table("user_corrections").insert(record).execute()

def load_corrections(client, user_id):
    response = (
        client.table("user_corrections")
        .select("created_at, language, original, suggested")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(500)
        .execute()
    )
    rows = response.data or []
    return [{
        "timestamp": row.get("created_at", ""),
        "language": row.get("language", ""),
        "original": row.get("original", ""),
        "suggested": row.get("suggested", ""),
    } for row in rows]

# Require an authenticated account before showing app features.
if "auth_user" not in st.session_state:
    st.session_state["auth_user"] = None
if not st.session_state["auth_user"]:
    auth_screen()
    st.stop()

client = supabase_client()
if client is None:
    st.session_state["auth_user"] = None
    st.error("Account service is unavailable. Please try again later.")
    st.stop()

user = st.session_state["auth_user"]
if "translation_result" not in st.session_state:
    st.session_state.translation_result = ""

st.markdown("""
<style>
.main-header {padding: 1.2rem 1.4rem; border-radius: 18px; background: linear-gradient(115deg,#102b27,#174d43); color:white; margin-bottom:1rem;}
.main-header h1 {color:white; margin:0;}
.main-header p {color:#d8eee7; margin:.35rem 0 0 0;}
.stButton>button {border-radius:12px; font-weight:600;}
.small-note {color:#64748b;font-size:.85rem;}
</style>
<div class="main-header">
  <h1>🌍 NaijaLingua AI</h1>
  <p>Translate Nigerian and world languages • Speak • Research • Learn from corrections</p>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.subheader("👤 Your account")
    st.caption(user.get("email", "Signed in"))
    if st.button("Sign out", use_container_width=True):
        try:
            client.auth.sign_out()
        except Exception:
            pass
        st.session_state["auth_user"] = None
        st.session_state.pop("supabase_session", None)
        st.session_state.pop("supabase_client_instance", None)
        st.rerun()
    st.divider()
    st.subheader("⚙️ Settings")
    voice_output = st.toggle("Enable spoken output", value=True)
    show_research_sources = st.toggle("Show research sources", value=True)
    st.divider()
    st.subheader("Language coverage")
    st.write("Hausa · Yoruba · Igbo · English · French · Arabic · Spanish · and more")
    st.caption("Language availability and voice quality depend on the underlying providers.")
    if get_api_key():
        st.success("AI services connected")
    else:
        st.info("Add an OpenAI API key for voice transcription and AI research summaries.")

tab_translate, tab_conversation, tab_research, tab_learning = st.tabs(
    ["✍️ Text & voice translate", "🗣️ Conversation", "🔎 AI research", "🧠 My learning"]
)

with tab_translate:
    st.subheader("Translate text or speech")
    c1, c2 = st.columns(2)
    with c1:
        source_name = st.selectbox("From", list(LANGUAGES.keys()), index=0, key="source_lang")
    with c2:
        target_options = [x for x in LANGUAGES.keys() if x != source_name]
        target_name = st.selectbox("To", target_options, index=target_options.index("Hausa") if "Hausa" in target_options else 0, key="target_lang")

    input_mode = st.radio("Input method", ["Type or paste text", "Record voice"], horizontal=True)
    source_text = ""
    if input_mode == "Type or paste text":
        source_text = st.text_area("Your text", placeholder="Type or paste a message to translate…", height=150)
    else:
        st.caption("Record a short message. Voice transcription requires your OpenAI API key.")
        audio_in = st.audio_input("Record your message")
        if audio_in and st.button("Transcribe recording"):
            try:
                with st.spinner("Transcribing audio…"):
                    source_text = transcribe_audio(audio_in, source_name)
                st.session_state["voice_transcript"] = source_text
                st.success("Transcription ready")
            except Exception as e:
                st.error(str(e))
        source_text = st.session_state.get("voice_transcript", "")
        if source_text:
            st.text_area("Recognized speech (you can edit it)", value=source_text, key="recognized_text", height=100)
            source_text = st.session_state.get("recognized_text", source_text)

    if st.button("Translate", type="primary", use_container_width=True):
        if not source_text.strip():
            st.warning("Enter text or record a message first.")
        else:
            try:
                with st.spinner("Translating…"):
                    st.session_state.translation_result = translate_text(source_text, LANGUAGES[source_name], LANGUAGES[target_name])
                    st.session_state.last_source = source_text
                    st.session_state.last_target = target_name
                    st.session_state.last_source_name = source_name
                st.success("Translation complete")
            except Exception as e:
                st.error(f"Translation failed: {e}")

    if st.session_state.translation_result:
        st.markdown("#### Translation")
        st.text_area("Translated text", value=st.session_state.translation_result, height=130)
        a, b, c = st.columns(3)
        with a:
            st.download_button("⬇️ Download text", st.session_state.translation_result, file_name="naijalingua-translation.txt")
        with b:
            if st.button("🔊 Speak translation", disabled=not voice_output):
                try:
                    with st.spinner("Creating audio…"):
                        speech = make_speech(st.session_state.translation_result, LANGUAGES[st.session_state.last_target])
                    st.audio(speech, format="audio/mp3")
                except Exception as e:
                    st.warning(f"Speech output may not be available for this language: {e}")
        with c:
            if st.button("Use as correction"):
                st.session_state.show_correction = True

        if st.session_state.get("show_correction"):
            st.markdown("**Save a correction to your private account history**")
            corrected = st.text_area("Enter your preferred/corrected translation", value=st.session_state.translation_result)
            if st.button("Save my correction"):
                try:
                    save_correction(client, user["id"], st.session_state.get("last_source", ""), corrected, st.session_state.last_target)
                    st.session_state.show_correction = False
                    st.success("Correction saved to your account.")
                except Exception as e:
                    st.error(f"Could not save correction: {e}")

with tab_conversation:
    st.subheader("Two-person conversation")
    st.write("Use this mode to translate each person's message into the other person's language.")
    left, right = st.columns(2)
    with left:
        person_a = st.selectbox("Person A speaks", list(LANGUAGES.keys()), index=0, key="person_a")
        text_a = st.text_area(f"Message in {person_a}", key="message_a", height=110)
        if st.button("Translate A → B", use_container_width=True):
            if text_a.strip():
                try:
                    st.session_state.convo_a = translate_text(text_a, LANGUAGES[person_a], LANGUAGES[st.session_state.get("person_b", "Hausa")])
                except Exception as e:
                    st.error(str(e))
    with right:
        person_b = st.selectbox("Person B speaks", [x for x in LANGUAGES.keys() if x != person_a], index=0, key="person_b")
        text_b = st.text_area(f"Message in {person_b}", key="message_b", height=110)
        if st.button("Translate B → A", use_container_width=True):
            if text_b.strip():
                try:
                    st.session_state.convo_b = translate_text(text_b, LANGUAGES[person_b], LANGUAGES[person_a])
                except Exception as e:
                    st.error(str(e))
    if st.session_state.get("convo_a"):
        st.info(f"Person B: {st.session_state.convo_a}")
    if st.session_state.get("convo_b"):
        st.info(f"Person A: {st.session_state.convo_b}")

with tab_research:
    st.subheader("Research a question")
    query = st.text_input("What would you like to research?", placeholder="Example: What are the main causes of flooding in Kano?")
    research_language = st.selectbox("Answer language", list(LANGUAGES.keys()), index=0, key="research_lang")
    if st.button("Search and research", type="primary"):
        if not query.strip():
            st.warning("Enter a research question.")
        else:
            try:
                with st.spinner("Searching the web…"):
                    results = research_web(query)
                if not results:
                    st.warning("No search results were returned. Try rephrasing your question.")
                else:
                    answer = summarize_research(query, results)
                    if answer:
                        if research_language != "English":
                            answer = translate_text(answer, "en", LANGUAGES[research_language])
                        st.markdown("### Research answer")
                        st.write(answer)
                        if voice_output and st.button("🔊 Read research answer aloud"):
                            try:
                                st.audio(make_speech(answer, LANGUAGES[research_language]), format="audio/mp3")
                            except Exception as e:
                                st.warning(f"Voice output unavailable: {e}")
                    else:
                        st.info("Add an OpenAI API key to generate an AI summary. Search results are shown below.")
                    if show_research_sources:
                        st.markdown("### Sources")
                        for item in results:
                            st.markdown(f"- [{item.get('title','Source')}]({item.get('href','')}) — {item.get('body','')}")
            except Exception as e:
                st.error(f"Research search failed: {e}")

with tab_learning:
    st.subheader("Your saved learning history")
    st.write("Your saved corrections are private to your account and available when you sign in again.")
    try:
        corrections = load_corrections(client, user["id"])
        if corrections:
            st.dataframe(corrections, use_container_width=True, hide_index=True)
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=["timestamp", "language", "original", "suggested"])
            writer.writeheader()
            writer.writerows(corrections)
            st.download_button("Download my corrections (CSV)", output.getvalue(), "naijalingua-corrections.csv", "text/csv")
        else:
            st.info("No corrections saved yet. Translate a phrase and use “Use as correction” to add your preferred wording.")
    except Exception as e:
        st.error(f"Could not load your learning history: {e}")
    st.caption("Your saved corrections are account-specific. They are not used to train a shared model.")
