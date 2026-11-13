import string

import streamlit as st

import api

st.set_page_config(page_title="socratic-mind")
st.title("socratic-mind")
st.button("Refresh", key="refresh")  # a click only reruns the script

MARKDOWN_ESCAPES = str.maketrans({c: "\\" + c for c in string.punctuation})


def plain(text: str) -> str:
    """Escape Markdown so user text shows exactly as typed."""
    return text.translate(MARKDOWN_ESCAPES)


def notify(message: str) -> None:
    """Keep a success message for the next run, then rerun."""
    st.session_state["notice"] = message
    st.rerun()


# The backend owns the state machine. These only turn a state into a label
# and name the one next state to ask for; the backend decides if it is allowed.
PROGRESS = {
    "TURN_1": "Turn 1 of 3",
    "TURN_2": "Turn 2 of 3",
    "TURN_3": "Turn 3 of 3",
    "COMPLETED": "Completed",
}
NEXT_STATE = {"TURN_1": "TURN_2", "TURN_2": "TURN_3", "TURN_3": "COMPLETED"}


def dilemma_fields(key: str, dilemma: dict | None = None) -> dict:
    """Draw the dilemma inputs; return exactly the fields the API accepts."""
    d = dilemma or {}
    return {
        "title": st.text_input(
            "Title",
            value=d.get("title", ""),
            max_chars=120,
            required=True,
            key=f"{key}-title",
        ),
        "prompt": st.text_area(
            "Prompt", value=d.get("prompt", ""), key=f"{key}-prompt"
        ),
        "category": st.text_input(
            "Category",
            value=d.get("category", ""),
            max_chars=50,
            key=f"{key}-category",
        ),
    }


if notice := st.session_state.pop("notice", None):
    st.success(notice)

# Streamlit forgets a widget's value once a run stops before drawing it (as
# st.stop() does when the backend is down). Copy the start-session thesis to a
# plain key first, so the form can start from it when it comes back.
version = st.session_state.setdefault("start_version", 0)
if f"start-{version}-thesis" in st.session_state:
    st.session_state["start_draft"] = st.session_state[f"start-{version}-thesis"]

try:
    with st.spinner("Loading dilemmas and sessions..."):
        dilemmas = api.list_dilemmas()
        sessions = api.list_sessions()
except api.BackendError as exc:
    st.error(plain(str(exc)))
    st.stop()  # nothing else on this page works without the backend
titles = {d["id"]: d["title"] for d in dilemmas}

browse, add, session_tab, start = st.tabs(
    ["Dilemmas", "Add a dilemma", "Sessions", "Start a session"]
)

with browse:
    if not dilemmas:
        st.info("No dilemmas yet. Add one in the 'Add a dilemma' tab.")
    for dilemma in dilemmas:
        did = dilemma["id"]
        label = f"{plain(dilemma['title'])} · {plain(dilemma['category'])}"
        with st.expander(label), st.form(f"dilemma-{did}"):
            changes = dilemma_fields(f"dilemma-{did}", dilemma)
            save_col, delete_col = st.columns(2)
            save = save_col.form_submit_button(
                "Save dilemma", key=f"dilemma-{did}-save", width="stretch"
            )
            delete = delete_col.form_submit_button(
                "Delete dilemma", key=f"dilemma-{did}-delete", width="stretch"
            )
            if save:
                if not changes["title"].strip():
                    st.warning("Give the dilemma a title before saving.")
                else:
                    try:
                        saved = api.update_dilemma(did, **changes)
                    except api.BackendError as exc:
                        st.error(plain(str(exc)))
                    else:
                        notify(f"Saved {plain(saved['title'])}.")
            if delete:
                try:
                    api.delete_dilemma(did)
                except api.BackendError as exc:
                    st.error(plain(str(exc)))
                else:
                    # 204 has no body, so the title comes from the list we showed.
                    notify(f"Deleted {plain(dilemma['title'])}.")

with add, st.form("add-dilemma", clear_on_submit=True):
    new_dilemma = dilemma_fields("add-dilemma")
    submitted = st.form_submit_button(
        "Add dilemma", key="add-dilemma-submit", width="stretch"
    )
    if submitted:
        if not new_dilemma["title"].strip():
            st.warning("Give the dilemma a title before saving.")
        else:
            try:
                created = api.create_dilemma(**new_dilemma)
            except api.BackendError as exc:
                st.error(plain(str(exc)))
            else:
                notify(f"Added {plain(created['title'])}.")

with session_tab:
    if not sessions:
        st.info("No sessions yet. Start one in the 'Start a session' tab.")
    for session in sessions:
        sid = session["id"]
        state = session["state"]
        progress = PROGRESS[state]
        title = titles.get(session["dilemma_id"], f"dilemma {session['dilemma_id']}")
        with st.expander(f"Session {sid} · {plain(title)} · {progress}"):
            with st.form(f"session-{sid}"):
                if state == "COMPLETED":
                    st.markdown(plain(session["thesis"]))
                    save = advance = False
                    delete = st.form_submit_button(
                        "Delete session", key=f"session-{sid}-delete", width="stretch"
                    )
                else:
                    thesis = st.text_area(
                        "Thesis", value=session["thesis"], key=f"session-{sid}-thesis"
                    )
                    save_col, next_col, delete_col = st.columns(3)
                    save = save_col.form_submit_button(
                        "Save thesis", key=f"session-{sid}-save", width="stretch"
                    )
                    advance = next_col.form_submit_button(
                        "Next turn", key=f"session-{sid}-next", width="stretch"
                    )
                    delete = delete_col.form_submit_button(
                        "Delete session", key=f"session-{sid}-delete", width="stretch"
                    )
                try:
                    if save:
                        api.update_session(sid, thesis=thesis)
                        notify(f"Saved the thesis of session {sid}.")
                    if advance:
                        moved = api.update_session(sid, state=NEXT_STATE[state])
                        notify(f"Session {sid}: {PROGRESS[moved['state']]}.")
                    if delete:
                        api.delete_session(sid)
                        notify(f"Deleted session {sid}.")
                except api.BackendError as exc:
                    st.error(plain(str(exc)))

with start:
    if not dilemmas:
        st.info("Add a dilemma first.")
    else:
        with st.form("start-session"):
            # New keys after each created session give an empty form; a
            # rejected submit keeps the same keys, so the typed thesis stays.
            dilemma_id = st.selectbox(
                "Dilemma",
                options=list(titles),
                format_func=titles.get,
                key=f"start-{version}-dilemma",
            )
            thesis = st.text_area(
                "Your thesis",
                value=st.session_state.get("start_draft", ""),
                key=f"start-{version}-thesis",
            )
            if st.form_submit_button(
                "Start session", key="start-session-submit", width="stretch"
            ):
                if not thesis.strip():
                    st.warning("Write your thesis before starting.")
                else:
                    try:
                        created = api.create_session(dilemma_id, thesis)
                    except api.BackendError as exc:
                        st.error(plain(str(exc)))
                    else:
                        st.session_state["start_version"] = version + 1
                        st.session_state.pop("start_draft", None)
                        notify(f"Started session {created['id']}.")
