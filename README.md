# NaijaLingua AI — authenticated Streamlit MVP

## What's included
- Email/password sign up and sign in using Supabase Auth.
- App access is gated until a user signs in.
- Sign out from the sidebar.
- Saved translation corrections persist in Supabase and are tied to the signed-in user.
- Row Level Security policies restrict each user to their own correction records.

## 1. Configure Supabase
1. Create a project at https://supabase.com/.
2. Open SQL Editor and run all of `supabase_setup.sql`.
3. In Project Settings → API, copy the Project URL and the publishable/anon key.
4. In Authentication → Providers → Email, enable email/password. For a public launch, keep email confirmation enabled.

## 2. Configure Streamlit secrets
In Streamlit Community Cloud → your app → Settings → Secrets, add:
```toml
SUPABASE_URL = "https://YOUR-PROJECT.supabase.co"
SUPABASE_ANON_KEY = "YOUR-SUPABASE-PUBLISHABLE-OR-ANON-KEY"
OPENAI_API_KEY = "your_openai_api_key"
```
`OPENAI_API_KEY` is optional for basic translation, but required for voice transcription and AI research summaries. Never commit secrets to GitHub. Never use the Supabase service-role key in this app.

For local testing, create `.streamlit/secrets.toml` with the same values.

## 3. Deploy
Push the project files to GitHub, then create/select the app at https://share.streamlit.io/. Set the main file to `app.py`, add the secrets above, and deploy/reboot.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Notes
- Password reset and Google/Apple sign-in are not included in this MVP.
- Corrections are saved only when a user explicitly clicks “Save my correction”. They are private account data and are not used to train a shared model.
- Translation quality/coverage and speech support vary by language.
- Creating this ZIP does not deploy the app; Supabase, GitHub, and Streamlit setup is still required.
