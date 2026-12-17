"""Agora Mind: prepare a negotiation, practise it, see how it went.

The UI contract (labels, keys, messages) is in CLAUDE.md. Every backend call
goes through api.py; the backend owns every rule and every computed fact
(verdicts, limits, best values, readiness steps, above_floor). This page turns
them into words and draws the numbers it was given.
"""

import string

import streamlit as st

import api

# --- words (CLAUDE.md, UI contract) ---

BRAND_NAME = "Agora Mind"
BRAND_TAGLINE = "Confidence starts with a conversation"
BRAND_DESCRIPTION = "Learn to negotiate. Build your confidence."

NO_SCENARIOS = "No negotiations yet. Start with New negotiation."
NO_TRIES = "No tries yet. Start practising to make your first one."
NO_ARGUMENTS = (
    "No arguments yet. Write the two or three things you most want them to hear."
)
NEW_TRY = "New try started. Your first message opens the conversation."
TEN_ROUNDS = "That's 10 rounds. Accept the offer or walk away."
SCRIPTED_REPLY = "The AI counterpart is offline, so this reply is scripted."
AI_PLAYS_THEM = "The AI counterpart plays them this way when it's online."
ANALYTICS_NOTE = "Anonymous usage analytics: counts only, never what you type."
PRACTICE_NOTE = (
    "Sent messages stay in this chat. To redo a round, choose "
    "**Try a different answer here** below your message."
)
PRACTICE_REPLAY_EXAMPLE = (
    "For example, if you redo round 2, you start a new chat from that moment. "
    "You can still open the original chat in your history."
)
NOT_A_NUMBER = (
    "'{typed}' isn't a number. Type the amount as digits, like 18,000 or 18k."
)
NUMBERS_CAPTION = "Use Edit to change your numbers or make a copy."

KIND_LABELS = {
    "JOB_TERMS": "Job terms",
    "PURCHASE": "Purchase",
    "FREELANCE": "Freelance",
}
KIND_NAMES = {**KIND_LABELS, "OTHER": "Other"}  # in Edit; OTHER shows its label
DIFFICULTY_LABELS = {"EASY": "Easy", "MEDIUM": "Medium", "HARD": "Hard"}
UNIT_LABELS = {
    "CURRENCY": "Money",
    "DAYS": "Days",
    "HOURS": "Hours",
    "PERCENT": "Percent",
    "COUNT": "Count",
}
UNIT_NAMES = {**UNIT_LABELS, "CUSTOM": "Other"}  # in Edit; CUSTOM shows its label
DIRECTION_LABELS = {"MORE": "More", "LESS": "Less"}

TACTICS = {
    "Ask for their range": "Before we go further, what range do you have in mind?",
    "Propose a trade": "If you can move on this, I can be flexible on something "
    "that matters to you.",
    "Ask what would make it possible": "What would need to happen for you to say "
    "yes to my number?",
}

# The backend's steps, in order: (key, words, why).
STEPS = [
    ("date_set", "Set a date", "Pick a date for the real conversation."),
    ("arguments", "Add talking points", "Save something you want to say in practice."),
    ("practised", "Send a practice message", "Try an opening and see their reply."),
    (
        "closed_above_floor",
        "Reach a deal you can accept",
        "Finish with terms that meet your limits.",
    ),
]

VERDICT_ICONS = {
    "REACHED_TARGET": ":material/flag:",
    "MAXED_OUT": ":material/check_circle:",
    "LEFT_ON_TABLE": ":material/trending_up:",
    "NO_DEAL": ":material/block:",
}

# Colors used inside the bars' HTML (fixed values, never user text).
PURPLE, GREEN, INK, MUTED = "#6853A3", "#47775F", "#30283E", "#655066"
TRACK, FILL, ROOM = "#ECE6F4", "#C9BFE6", "#CFE3D5"

MODE_BACKGROUNDS = {"light": "olive-hills.webp", "dark": "moonlit-sanctuary.webp"}
MODE_SCENARIO_ART = {
    "light": "practice-desk.webp",
    "dark": "practice-desk-rain.webp",
}

# Only what the theme in .streamlit/config.toml cannot do. One static string;
# selectors are data-testid attributes or st-key-* classes only.
CSS = """
<style>
.stApp { background-color: #F8F5EF; }
[data-testid="stMainBlockContainer"] {
  max-width: 1180px; padding: 4rem clamp(1rem, 4vw, 3rem) 3rem;
}
[data-testid="stHeader"] { background: #F8F5EF; }
[data-testid="stExpandSidebarButton"] {
  position: fixed; left: 0.5rem; top: 0.25rem; width: 44px; min-height: 44px;
  border-radius: 10px; border: 1px solid #A799B6; background: #EBDDE8;
}
[data-testid="stExpandSidebarButton"]:hover { background: #F4F0FA; }
[data-testid="stSidebar"] { border-right: 1px solid #E9D6CB; }
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
  justify-content: flex-start; border-radius: 12px; padding: 0.45rem 0.8rem;
  border: none; color: #30283E;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] *,
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] * {
  justify-content: flex-start; text-align: left;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
  background: #EBDDE8;
}
[class*="st-key-nav-entry-"] { gap: 2px; }
[class*="st-key-nav-entry-"] [data-testid="stBaseButton-tertiary"],
[class*="st-key-nav-entry-"] [data-testid="stBaseButton-primary"] {
  padding-top: 0.3rem; padding-bottom: 0.3rem;
}
[class*="st-key-nav-entry-"] [data-testid="stCaptionContainer"] {
  padding-left: 0.8rem;
}
.st-key-nav-heading [data-testid="stCaptionContainer"],
[class*="st-key-label-"] p {
  text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600;
  font-size: 0.8rem; color: #655066;
}
.st-key-nav-heading [data-testid="stCaptionContainer"] { margin: 1rem 0 0.2rem; }
/* The entire profile row, including its chevron, is one click target. */
.st-key-profile_menu [data-testid="stPopoverButton"] {
  min-height: 48px; border: 1px solid #A799B6; border-radius: 12px;
  padding: 0.4rem 0.75rem; background: #F4F0FA;
}
.st-key-profile_menu [data-testid="stPopoverButton"]:hover,
.st-key-profile_menu [data-testid="stPopoverButton"][aria-expanded="true"] {
  background: #EBDDE8; border-color: #6853A3;
}
.st-key-profile_menu [data-testid="stPopoverButton"] * { pointer-events: none; }
.st-key-profile_menu [data-testid="stPopoverButton"] > div {
  width: 100%; justify-content: space-between;
}
.st-key-profile_menu [data-testid="stPopoverButton"] p {
  display: flex; align-items: center; gap: 0.6rem; text-align: left;
}
.st-key-profile_menu [data-testid="stPopoverButton"] img {
  width: 32px !important; height: 32px !important; max-height: none !important;
  border-radius: 50%;
}
[data-testid="stPopoverBody"]:has(.st-key-profile-tiles) {
  border: 1px solid #A799B6; box-shadow: 0 8px 24px #30283E35;
}
.st-key-profile-tiles {
  border: 1px solid #A799B6; border-radius: 12px;
  padding: 0.6rem; background: #F4F0FA;
}
.st-key-profile-tiles { flex-wrap: wrap; justify-content: center; gap: 0.4rem; }
[class*="st-key-profile_pick_"] button {
  width: 52px; height: 52px; min-height: 0; padding: 4px; border-radius: 999px;
  border: 2px solid transparent; background: transparent;
}
[class*="st-key-profile_pick_"] button[kind="primary"],
[class*="st-key-profile_pick_"] [data-testid="stBaseButton-primary"] {
  border-color: #6853A3; background: #EBDDE8;
}
[class*="st-key-profile_pick_"] img {
  height: 40px !important; width: 40px !important; max-height: none !important;
  max-width: none !important; border-radius: 50%; object-fit: cover;
}
[class*="st-key-setup_change_"] button [data-testid="stMarkdownContainer"] {
  position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap;
}
[class*="st-key-setup_change_"] button { min-height: 0; padding: 0 0.2rem; }
h1 { font-size: clamp(1.85rem, 4vw, 2.9rem) !important; letter-spacing: -0.025em; }
:where(h1, h2, h3, p, label) { overflow-wrap: anywhere; }
[data-testid="stColumn"] { min-width: 0; }
:is(.stApp, [data-testid="stDialog"]) button { min-height: 44px; }
.st-key-overview-header, [class*="st-key-card-"],
.st-key-room-steps, .st-key-track, .st-key-revealed,
.st-key-draft-card, [class*="st-key-try-"], [class*="st-key-box-"] {
  background: #FFFDFA;
}
[class*="st-key-num-"] p, [class*="st-key-numt-"] p {
  font-family: SourceSerif4, Georgia, serif;
  font-size: clamp(1.05rem, 1.5vw, 1.55rem); font-weight: 600; margin: 0;
  overflow-wrap: anywhere;
}
[class*="st-key-numt-"] p { color: #6853A3; }
[class*="st-key-monogram-"], [class*="st-key-mono-"] {
  background: #F6E3D6; width: 46px; height: 46px; min-width: 46px;
  border-radius: 999px; align-items: center; justify-content: center;
}
[class*="st-key-monogram-"] p, [class*="st-key-mono-"] p {
  margin: 0; font-weight: 600; color: #30283E;
}
[class*="st-key-you-"] {
  background: #EBDDE8; border-radius: 18px; padding: 0.8rem 1.15rem;
  max-width: 75%; margin-left: auto;
}
[class*="st-key-branchrow-"] { margin-top: -0.6rem; }
[class*="st-key-round-"] p {
  display: flex; align-items: center; gap: 1rem; text-transform: uppercase;
  letter-spacing: 0.08em; color: #655066;
}
[class*="st-key-round-"] p::before, [class*="st-key-round-"] p::after {
  content: ""; flex: 1; border-top: 1px solid #E9D6CB;
}
[class*="st-key-arg-"] {
  background: #F4F0FA; border-radius: 16px; padding: 0.85rem 1.1rem;
}
[class*="st-key-quote-"] {
  background: #F8F5EF; border-radius: 12px; padding: 0.6rem 0.9rem;
}
[class*="st-key-connector-"] {
  border-left: 2px solid #E9D6CB; border-bottom: 2px solid #E9D6CB;
  border-bottom-left-radius: 12px; height: 2.4rem; width: 40%; margin-left: 45%;
}
[class*="st-key-here-"] { border: 1.5px solid #6853A3; border-radius: 18px; }
[data-testid="stChatInput"] {
  box-shadow: 0 6px 24px rgba(42, 37, 64, 0.08); border-radius: 18px;
}
[data-testid="stChatMessage"] {
  background: transparent; padding-top: 0.25rem; padding-bottom: 0.25rem;
}
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"],
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] img {
  width: 40px; height: 40px; min-width: 40px; border-radius: 50%;
  background: none; object-fit: cover; -webkit-user-drag: none;
}
[data-testid="stChatMessage"]:has([class*="st-key-you-"]) {
  flex-direction: row-reverse;
}
.st-key-quick-replies [role="radiogroup"] { flex-wrap: wrap; }
.st-key-quick-replies [role="radio"] { white-space: normal; overflow-wrap: anywhere; }
.st-key-on-the-table {
  border-top: 1px solid #E9D6CB; padding-top: 0.5rem; gap: 0.6rem;
}
.st-key-track [data-testid="stExpander"] details { border: none; }
[data-testid="stProgressBarTrack"] { background: #ECE6F4; }
[data-testid="stBottomBlockContainer"] {
  max-width: 1180px; margin-left: auto; margin-right: auto;
  padding-inline: clamp(1rem, 4vw, 3rem);
}
@media (max-width: 640px) {
  [data-testid="stBottomBlockContainer"] { padding-left: 1rem; padding-right: 1rem; }
}
[data-testid="stCaptionContainer"] { opacity: 1; color: #655066; }
.st-key-overview-header {
  border: 1px solid #E9D6CB;
  background-color: #FFF0E3; background-position: right center;
  background-repeat: no-repeat; background-size: cover;
  padding: clamp(1.25rem, 3vw, 2.2rem);
  box-shadow: 0 5px 20px #6941350D;
}
.st-key-home-copy { max-width: min(37rem, 63%); }
.st-key-home-copy h1 {
  font-size: clamp(2.1rem, 4.2vw, 3.7rem) !important;
  line-height: 1.02; padding: 0;
}
.st-key-home-copy [data-testid="stCaptionContainer"] {
  font-weight: 600; letter-spacing: 0.075em; text-transform: uppercase;
}
.brand-lockup { display: flex; align-items: center; gap: 0.65rem; }
.brand-lockup img { width: 48px; height: 48px; flex: none; }
.brand-lockup span { display: block; }
.brand-wordmark {
  font: 600 1.4rem/1.1 SourceSerif4, Georgia, serif;
  color: var(--brand-ink, #30283E);
}
.brand-tagline {
  margin-top: 0.25rem; font-size: 0.75rem; color: var(--brand-ink, #30283E);
}
.st-key-mobile-brand { display: none; }
@media (max-width: 768px) {
  .st-key-mobile-brand { display: flex; }
  .st-key-mobile-brand .brand-lockup img { width: 36px; height: 36px; }
}
.st-key-home-actions { gap: 0.5rem; }
.st-key-home-actions button [data-testid="stMarkdownContainer"],
.st-key-home-actions button p,
[class*="st-key-nav_scenario_"] button p {
  white-space: normal; overflow: visible; overflow-wrap: anywhere;
  text-overflow: clip; -webkit-line-clamp: unset; line-clamp: unset;
}
.st-key-home-actions button p { text-align: left; }
[class*="st-key-delete_nav_"] button { min-height: 44px; }
[class*="st-key-card-"] {
  position: relative; isolation: isolate;
  border-top: 3px solid #E8C18B;
  box-shadow: 0 4px 14px #69413510;
}
/* Extend the existing Open button's hit area to the card. */
[class*="st-key-card-"] [class*="st-key-open_room_"] { position: static; }
[class*="st-key-card-"] [class*="st-key-open_room_"] button::after {
  content: ""; position: absolute; inset: 0; z-index: 1;
  border-radius: inherit; cursor: pointer;
}
[class*="st-key-card-"]:has([class*="st-key-open_room_"] button:hover) {
  border-color: #6853A3;
}
[class*="st-key-card-"]:has([class*="st-key-open_room_"] button:focus-visible) {
  outline: 3px solid #6853A3; outline-offset: 2px;
}
[class*="st-key-card-"] [class*="st-key-delete_card_"] button {
  position: relative; z-index: 2;
}
.scenario-mark {
  display: grid; place-items: center; width: 48px; height: 48px;
  border-radius: 10px; background: #EBDDE8; color: #6853A3;
  font-family: "Material Symbols Rounded"; font-size: 26px;
}
.scenario-mark-purchase { background: #D9EBDD; color: #234C37; }
.scenario-mark-freelance { background: #F6E3D6; color: #A04E2A; }
.st-key-home-progress { background: #FFFDFA; }
.st-key-home-progress [data-testid="stProgressBar"] > div > div {
  background-color: #47775F;
}
.st-key-home-dashboard .scenario-art {
  display: block; width: 100%; height: 100%; min-height: 10rem;
  aspect-ratio: 4 / 5; object-fit: cover; border-radius: 12px;
}
.st-key-home-dashboard [class*="st-key-card-"] { border-color: #D99E5E; }
.st-key-home-guide [data-testid="stExpander"] details > summary {
  min-height: 44px;
}
[class*="st-key-home-learning-step-"] {
  background: #FFFDFA; border: 1px solid #E9D6CB;
  border-radius: 16px; padding: 1rem;
}
[class*="st-key-home-learning-step-"] p { margin-bottom: 0; }
@media (max-width: 800px) {
  .st-key-home-dashboard [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  .st-key-home-dashboard [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 100%; width: 100%;
  }
  .st-key-home-dashboard .scenario-art { display: none; }
  .st-key-overview-header { gap: 0.75rem; }
  .st-key-home-copy { max-width: 100%; gap: 0.75rem; }
  .st-key-home-copy h1 {
    font-size: clamp(1.9rem, 7.4vw, 3rem) !important;
  }
  .st-key-home-actions { flex-direction: column; align-items: stretch; }
  .st-key-home-actions > div, .st-key-home-actions button {
    width: 100%;
  }
  .st-key-home-guide [data-testid="stExpander"] details {
    background-color: var(--home-surface);
  }
}
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding: 3.5rem 1rem 1.5rem; }
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 100%; width: 100%;
  }
}
.st-key-round-clock { border-left: 2px solid #A79FC0; padding-left: 1rem; }
.st-key-round-clock-late { border-left-color: #A04E2A; }
.round-meter { display: flex; gap: 4px; }
.round-meter span { flex: 1; height: 4px; border-radius: 2px; background: #DED7E5; }
.round-meter .played { background: #6853A3; }
.st-key-round-clock-late .round-meter .played { background: #A04E2A; }
.st-key-track {
  border-top: 3px solid #6853A3;
  box-shadow: 0 3px 12px rgba(42, 37, 64, 0.05);
}
[class*="st-key-offer-term-"] {
  background: #F9F6F1; border-radius: 10px; padding: 0.75rem 0.85rem;
  font-variant-numeric: tabular-nums;
}
[class*="st-key-them-"] {
  background: #FFFDFA; border: 1px solid #E9D6CB;
  border-radius: 4px 14px 14px 14px; padding: 0.8rem 1.15rem;
}
[class*="st-key-you-"] { border-radius: 14px 4px 14px 14px; }
@keyframes reply-arrives {
  from { opacity: 0.55; transform: translateY(5px); }
  to { opacity: 1; transform: translateY(0); }
}
@media (prefers-reduced-motion: no-preference) {
  [class*="st-key-them-arriving-"] { animation: reply-arrives 260ms ease-out both; }
}
@media (max-width: 640px) {
  [class*="st-key-you-"] { max-width: 94%; }
}
/* Centre the primary action without stretching it across a wide room. */
.st-key-room-practice { padding: 0.65rem 0 1.15rem; }
.st-key-room-practice [class*="st-key-start_"] {
  max-width: 30rem; align-self: center;
}
.st-key-room-practice button { min-height: 3.5rem; }
.st-key-room-practice button p { font-size: 1.12rem; font-weight: 600; }
.st-key-box-practice-intro { padding: clamp(1.1rem, 3.5vw, 3rem); }
.practice-art {
  display: block; width: 100%; aspect-ratio: 3 / 2; object-fit: cover;
  border-radius: 14px; background: #DFA27C;
}
.practice-transition { display: none; }
@media (prefers-reduced-motion: no-preference) {
  .practice-transition {
    display: block; position: fixed; inset: 0; z-index: 20;
    background: #FFFDFA; pointer-events: none;
    animation: practice-cover-away 280ms ease-out both;
  }
}
@keyframes practice-cover-away {
  from { opacity: 1; }
  to { opacity: 0; visibility: hidden; }
}
/* Key actions and completion stay identifiable by label and shape. */
[class*="st-key-step-done-"], [class*="st-key-step-pending-"] {
  padding: 0.55rem 0.75rem; border-radius: 10px; gap: 0.25rem;
}
[class*="st-key-step-done-"] {
  background: #D9EBDD; border-left: 4px solid #367352;
}
[class*="st-key-step-pending-"] { border-left: 4px solid #A799B6; }
[class*="st-key-step-done-"] p { color: #234C37; }
[class*="st-key-step-done-"] strong { color: inherit; }
.st-key-box-chat-help { border-left: 4px solid #6853A3; }
.st-key-box-chat-help h3 { font-size: 1.28rem; }
[data-testid="stDialog"]:has(.st-key-edit-actions) {
  background-color: rgb(43 39 49 / 24%);
  scroll-padding-bottom: 5rem;
}
[data-testid="stDialog"] > div:has(.st-key-edit-actions) { overflow: visible; }
[data-testid="stDialog"] [role="dialog"]:has(.st-key-edit-actions) {
  background-color: #FFFDFA;
  border-radius: 24px;
}
.st-key-edit-lock { background: #F4F0FA; border-left: 4px solid #6853A3; }
[data-testid="stLayoutWrapper"]:has(> .st-key-edit-actions) {
  position: sticky; bottom: 0; z-index: 2;
}
.st-key-edit-actions {
  background: #FFFDFA; padding: 0.55rem 0;
}
.st-key-quick-replies [role="radio"] { min-height: 44px; }
[data-testid="stDialog"] [class*="st-key-confirm_delete_"] button[kind="primary"] {
  background: #A3333D; border-color: #A3333D; color: #FFFFFF;
}
[data-testid="stDialog"] [class*="st-key-confirm_delete_"] button:hover {
  background: #852731; border-color: #852731;
}
[data-testid="stMainBlockContainer"] button:focus-visible,
[data-testid="stDialog"] button:focus-visible {
  outline: 3px solid #6853A3; outline-offset: 3px;
}
.message-anchor { scroll-margin-top: 5rem; }
</style>
"""

DARK_COLORS = {
    "#F8F5EF": "#252139",
    "#FFFDFA": "#302941",
    "#FFF0E3": "#302941",
    "#30283E": "#F5EFFC",
    "#E9D6CB": "#40374F",
    "#655066": "#CBC0D9",
    "#EBDDE8": "#423454",
    "#F4F0FA": "#30263E",
    "#F6E3D6": "#573831",
    "#F9F6F1": "#2A2439",
    "#A04E2A": "#FFB889",
    "#6853A3": "#BFACFF",
    "#D9EBDD": "#244535",
    "#234C37": "#DAF4E2",
    "#DED7E5": "#423752",
}

DARK_WIDGETS = """
<style>
.stApp, [data-testid="stHeader"], [data-testid="stBottom"] > div {
  color-scheme: dark; background-color: #252139; color: #F5EFFC;
}
.stApp {
  --brand-ink: #F5EFFC;
}
[data-testid="stHeader"] { background-color: #252139E5; }
[data-testid="stSidebar"] {
  background: #302941;
}
[data-testid="stPopoverBody"],
[data-testid="stDialog"] [role="dialog"] {
  background: #302941; color: #F5EFFC; color-scheme: dark;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(h1, h2, h3, p, strong, label, input, textarea, select, button) {
  color: #F5EFFC;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"]) a {
  color: #BFACFF;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is([data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div,
      [data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"],
      [data-testid="stNumberInputContainer"], [role="combobox"],
      [data-testid="stChatInput"], [data-testid="stFileUploaderDropzone"]),
[data-testid="stChatInput"] > div:first-child {
  background-color: #2A2439; border-color: #655477; color: #F5EFFC;
}
:is([role="listbox"], [role="option"], [data-baseweb="menu"]) {
  background-color: #30263E; color: #F5EFFC;
}
[role="option"]:hover, [role="option"][aria-selected="true"] {
  background-color: #453658;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(input, textarea) { background-color: transparent; }
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(input, textarea)::placeholder { color: #B5A9C5; }
[data-testid="stDialog"] :is(input, textarea):disabled {
  color: #CBC0D9; -webkit-text-fill-color: #CBC0D9; opacity: 1;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(button[kind="secondary"], button[kind="secondaryFormSubmit"],
      [role="radio"], [role="tab"]) {
  background-color: #30263E; border-color: #655477; color: #F5EFFC;
}
:is(.stApp, [data-testid="stPopoverBody"])
  [role="radio"][aria-checked="true"] { border-color: #BFACFF; }
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(button[kind="primary"], button[kind="primaryFormSubmit"]) {
  background: #6946AB;
}
[data-testid="stAlertContainer"] {
  background-color: #423454; color: #F5EFFC; border: 1px solid #756086;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
  background-color: #244535; border-color: #5D9770;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
  background-color: #573831; border-color: #B07B59;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
  background-color: #532E42; border-color: #B5758D;
}
[data-testid="stAlertContainer"] :is(p, strong, li, a) { color: #F5EFFC; }
.st-key-home-guide [data-testid="stExpander"] details > summary {
  background-color: #302941; color: #F5EFFC;
}
.st-key-home-guide [data-testid="stExpander"]
  details > summary:is(:hover, :focus-visible) {
  background-color: #423454; color: #F5EFFC;
}
[data-testid="stDialog"] [data-testid="stExpander"] details > summary {
  background: #302941; color: #F5EFFC;
}
[data-testid="stDialog"] [data-testid="stExpander"] details > summary:hover {
  background: #423454;
}
[data-testid="stDialog"] [role="tab"][aria-selected="true"] {
  border-bottom: 3px solid #BFACFF; color: #F5EFFC;
}

[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlockBorderWrapper"] {
  border-color: #40374F;
}
.stApp [data-testid="stExpandSidebarButton"] span,
.stApp [data-testid="stSidebarCollapseButton"] span { color: #F5EFFC; }
.stApp .bar-tick { border-left-color: #A79FC0 !important; }
.stApp .bar-dot { background: #C9B8FF !important; }
.stApp .bar-rail { background: #413750 !important; }
.stApp [class*="st-key-profile_pick_"] button { background: transparent; }
</style>
"""

MARKDOWN_ESCAPES = str.maketrans({c: "\\" + c for c in string.punctuation})


def plain(text: str) -> str:
    """Escape Markdown so user and backend text shows exactly as written."""
    return text.translate(MARKDOWN_ESCAPES)


# --- numbers, dates and words ---


def fmt_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def unit_of(source) -> str:
    """The unit spec fmt_value takes: the unit, or "CUSTOM:<label>"."""
    if source["unit"] == "CUSTOM":
        return f"CUSTOM:{source.get('unit_label', '')}"
    return source["unit"]


def kind_name(source) -> str:
    """The kind in words: the built-in word, or the scenario's own label."""
    if source["kind"] == "OTHER":
        return source.get("kind_label") or "Other"
    return KIND_LABELS[source["kind"]]


def fmt_value(value: float, unit: str) -> str:
    """`unit` is a unit, or "CUSTOM:<label>" (see unit_of): 3 -> "3 sessions"."""
    number = fmt_number(value)
    if unit.startswith("CUSTOM"):
        return f"{number} {unit.partition(':')[2]}".strip()
    if unit == "DAYS":
        return f"{number} day" if value == 1 else f"{number} days"
    if unit == "HOURS":
        return f"{number} hour" if value == 1 else f"{number} hours"
    if unit == "PERCENT":
        return f"{number}%"
    return number


def fmt_change(change: float, unit: str) -> str:
    """The difference between two offers the backend sent, with its sign."""
    sign = "+" if change > 0 else "−"
    return f"{sign}{fmt_value(abs(change), unit)}"


def fmt_day(iso: str | None) -> str:
    if not iso:
        return "no date"
    when = api.local_time(iso, TZ)
    return f"{when:%a} {when.day} {when:%b}"


def fmt_meeting(iso: str | None) -> str:
    if not iso:
        return "no date"
    when = api.local_time(iso, TZ)
    return f"{when:%a} {when.day} {when:%b}, {when:%H:%M}"


def parse_number(text: str) -> float | None:
    """ "18000", "18,000", "18k", "12.5", "1.5k" -> a number; anything else None."""
    cleaned = text.strip().lower().replace(",", "").replace(" ", "")
    factor = 1.0
    if cleaned.endswith("k"):
        cleaned, factor = cleaned[:-1], 1000.0
    if not cleaned or cleaned == "." or cleaned.count(".") > 1:
        return None
    if any(c not in string.digits + "." for c in cleaned):
        return None
    return float(cleaned) * factor


def plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def step_words(summary: api.Summary) -> list[tuple[bool, str, str]]:
    """The backend's four steps, in order, as (done, words, why)."""
    steps = summary["steps"]
    return [(bool(steps.get(key)), words, why) for key, words, why in STEPS]


def step_line(done: bool, words: str) -> str:
    """The mark and the words; a done step also says "Done" in words."""
    if done:
        return f":green[:material/check_circle:] **{words}** :green-badge[Done]"
    return f":gray[:material/radio_button_unchecked:] {words}"


def show_step(number: int, done: bool, words: str, why: str) -> None:
    state = "done" if done else "pending"
    with st.container(key=f"step-{state}-{number}"):
        st.markdown(step_line(done, plain(words)))
        st.caption(plain(why))


def floor_words(above: bool | None) -> str:
    return ":green[above your floor]" if above else ":orange[below your floor]"


def verdict_words(row: api.OutcomeRow) -> str:
    verdict = row["verdict"]
    if verdict == "REACHED_TARGET":
        words = "Reached your target"
    elif verdict == "MAXED_OUT":
        words = "Got all they could give"
    elif verdict == "LEFT_ON_TABLE":
        words = f"Left {fmt_value(row['gap_to_limit'] or 0, unit_of(row))} on the table"
    else:
        words = "No deal"
    return f"{VERDICT_ICONS[verdict]} {plain(words)}"


def try_numbers(attempts: list[api.Attempt]) -> dict[int, int]:
    """Try numbers follow creation order (ids) within the scenario."""
    ordered = sorted(attempts, key=lambda a: a["id"])
    return {a["id"]: n for n, a in enumerate(ordered, 1)}


def on_round(attempt: api.Attempt) -> int:
    return min(attempt["rounds_used"] + 1, attempt["max_rounds"])


def first_upper(text: str) -> str:
    return text[:1].upper() + text[1:]


# --- the bars and the ring: HTML from numbers and fixed words only ---


def _pos(value: float, start: float, end: float) -> float:
    """Where `value` sits between start (0%) and end (100%), either direction."""
    if end == start:
        return 0.0
    return max(0.0, min(100.0, (value - start) / (end - start) * 100))


def _marker(left: float, html: str) -> str:
    return (
        f'<span style="position:absolute;left:{left:.2f}%;top:50%;'
        f'transform:translate(-50%,-50%);">{html}</span>'
    )


DOT_SIZE = 10  # the one dot a bar may have: no ring, no shadow, no border


def _dot() -> str:
    return (
        f'<span class="bar-dot" style="display:block;width:{DOT_SIZE}px;'
        f'height:{DOT_SIZE}px;border-radius:50%;background:{PURPLE};"></span>'
    )


def _tick(color: str, dashed: bool = False, height: int = 22) -> str:
    style = "dashed" if dashed else "solid"
    return (
        f'<span class="bar-tick" style="display:block;width:0;height:{height}px;'
        f'border-left:2px {style} {color};"></span>'
    )


EXTRA_COLOR = "#7A7486"  # a fork's parent: a muted dashed tick


def bar_html(
    *,
    aria: str,
    start: float,
    end: float,
    floor: float,
    fill_to: float | None = None,
    past: list[float] | tuple = (),
    current: float | None = None,
    room: tuple[float, float] | None = None,
    line: float | None = None,
    parent: float | None = None,
    target: float | None = None,
    gradient: bool = False,
    height: int = 32,
) -> str:
    """One horizontal bar, display-only, with no text on it (CLAUDE.md: no
    floating labels; its words are a legend row drawn by legend()). Every
    value is a number; ticks mark the values and only `current` is a dot."""
    target = end if target is None else target

    def span(cls: str, left: float, width: float, color: str) -> str:
        return (
            f'<span class="{cls}" style="position:absolute;left:{left:.2f}%;'
            f"width:{width:.2f}%;top:50%;height:6px;transform:translateY(-50%);"
            f'border-radius:3px;background:{color};"></span>'
        )

    tick = max(12, height - 10)
    rail = "linear-gradient(90deg,#F6E3D6,#EBDDE8)" if gradient else TRACK
    parts = [span("bar-rail", 0, 100, rail)]
    if room is not None:
        a, b = sorted((_pos(room[0], start, end), _pos(room[1], start, end)))
        parts.append(span("bar-room", a, b - a, ROOM))
    if fill_to is not None:
        parts.append(span("bar-fill", 0, _pos(fill_to, start, end), FILL))
    parts.append(_marker(_pos(start, start, end), _tick(MUTED, height=tick)))
    parts.append(_marker(_pos(target, start, end), _tick(MUTED, height=tick)))
    parts.append(_marker(_pos(floor, start, end), _tick(INK, True, tick)))
    if line is not None:
        parts.append(_marker(_pos(line, start, end), _tick(GREEN, height=height)))
    for value in past:
        parts.append(_marker(_pos(value, start, end), _tick("#8E80C4", height=12)))
    if parent is not None:
        parts.append(_marker(_pos(parent, start, end), _tick(EXTRA_COLOR, True)))
    if current is not None:
        parts.append(_marker(_pos(current, start, end), _dot()))
    return (
        f'<div role="img" aria-label="{aria}" style="margin:0.2rem 0 0.2rem;">'
        f'<div style="position:relative;height:{height}px;">{"".join(parts)}</div>'
        "</div>"
    )


def aria_value(value: float, unit: str) -> str:
    """A value inside an aria-label. A custom unit's label is user text, and
    user text never goes into HTML, so there it is the number alone."""
    if unit.startswith("CUSTOM"):
        return fmt_number(value)
    return fmt_value(value, unit)


def legend(
    unit: str,
    *,
    start: float,
    floor: float,
    target: float,
    line: float | None = None,
    parent: tuple[int, float] | None = None,
    dot: tuple[str, float] | None = None,
) -> None:
    """The words of a bar, as a legend row under it (normal Streamlit text):
    one entry per mark the bar has, in a fixed order."""

    def value(v: float) -> str:
        return plain(fmt_value(v, unit))

    parts = [
        f"▏Now {value(start)}",
        f"┆ Your floor {value(floor)}",
        f"▏Target {value(target)}",
    ]
    if line is not None:
        parts.append(f":green[▎Their line {value(line)}]")
    if parent is not None:
        parts.append(f"┆ Try {parent[0]} {value(parent[1])}")
    if dot is not None:
        parts.append(f":violet[●] {dot[0]} {value(dot[1])}")
    st.caption(" · ".join(parts))


def numbers_aria(item: api.Item) -> str:
    unit = unit_of(item)
    return (
        f"Now {aria_value(item['start_value'], unit)}, your floor "
        f"{aria_value(item['walk_away_value'], unit)}, target "
        f"{aria_value(item['target_value'], unit)}"
    )


# --- navigation, notices and errors ---


def open_screen(notice: str | None = None, **params: object) -> None:
    """Show another screen (kept in the URL, so a reload stays there)."""
    if "theme" in st.query_params:
        params["theme"] = st.query_params["theme"]
    st.session_state.pop("practice_entered", None)
    st.session_state.pop("message_index_for", None)
    st.session_state["scroll_to_top"] = True
    st.query_params.from_dict(params)
    if notice:
        st.session_state["notice"] = notice
    st.rerun()


def backend_down(error: api.BackendError) -> None:
    st.error(plain(str(error)))
    st.stop()  # nothing else works without the backend


def load(spinner: str, call, *args):
    """A read the screen needs. Any failure is shown with its next step."""
    try:
        with st.spinner(spinner):
            return call(*args)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.NotFound as error:
        st.query_params.clear()
        st.error(plain(str(error)))
        st.stop()
    except api.BackendError as error:
        st.error(plain(str(error)))
        st.stop()


def write(call, *args, hint: str = ""):
    """A write that returns a record. None after showing the error in words."""
    try:
        with st.spinner("Saving…"):
            return call(*args)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        st.error(plain(f"{api.describe_422(error.detail)} {hint}".strip()))
    except api.BackendError as error:
        st.error(plain(str(error)))
    return None


def delete(call, *args) -> bool:
    """A delete (204, no body). True when it worked."""
    try:
        with st.spinner("Saving…"):
            call(*args)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        st.error(plain(str(error)))
        return False
    return True


def clear_negotiation_deletion() -> None:
    st.session_state.pop("negotiation_to_delete", None)


@st.dialog("Delete negotiation?", on_dismiss=clear_negotiation_deletion)
def confirm_negotiation_deletion(sid: int, title: str) -> None:
    st.markdown(f"**{plain(title)}**")
    st.write("This permanently deletes the negotiation and all its practice attempts.")
    keep, remove = st.columns(2)
    if keep.button("Cancel", width="stretch"):
        clear_negotiation_deletion()
        st.rerun()
    if remove.button(
        "Delete permanently",
        key="confirm_delete_scenario",
        type="primary",
        width="stretch",
    ):
        if delete(api.delete_scenario, sid, True):
            clear_negotiation_deletion()
            open_screen(f"Deleted “{title}”.")


def delete_negotiation_button(
    scenario: api.Scenario, key: str, *, sidebar: bool = False
) -> None:
    if st.button(
        "Delete" if sidebar else "Delete negotiation",
        icon=":material/delete:",
        key=key,
        type="tertiary",
        help=f"Delete negotiation: {scenario['title']}" if sidebar else None,
    ):
        st.session_state["negotiation_to_delete"] = (scenario["id"], scenario["title"])


def start_try(scenario_id: int) -> None:
    created = write(api.create_attempt, scenario_id)
    if created is not None:
        open_screen(NEW_TRY, attempt=created["id"])


def open_new() -> None:
    """New negotiation: the session's copy of a set-up is dropped, so a draft
    on the backend is offered with "Continue your draft or start over?"."""
    st.session_state.pop("setup", None)
    open_screen(new=1)


def continue_draft(draft: dict) -> None:
    """The sidebar's draft entry: go on with it without asking."""
    st.session_state["setup"] = restore_setup(draft)
    open_screen(new=1)


# --- sidebar ---


def brand_logo(*, compact: bool = False) -> None:
    mark = "mark-dark.svg" if appearance_theme() == "dark" else "mark.svg"
    tagline = "" if compact else f'<span class="brand-tagline">{BRAND_TAGLINE}</span>'
    st.html(
        '<div class="brand-lockup">'
        f'<img src="/app/static/branding/{mark}" alt="">'
        f'<div><span class="brand-wordmark">{BRAND_NAME}</span>{tagline}</div></div>'
    )


PROFILE_AVATARS = {
    "preset-1": ("Avatar 1", "/app/static/avatars/avatar-man.webp"),
    "preset-2": ("Avatar 2", "/app/static/avatars/avatar-woman.webp"),
}


def selected_avatar(profile: api.Profile) -> str:
    avatar = profile["avatar"]
    return avatar if avatar in PROFILE_AVATARS else "preset-1"


def profile_problem(error: api.BackendError) -> None:
    """A profile write failed in a callback: say it in the popover next run."""
    if isinstance(error, api.InvalidInput):
        st.session_state["profile_error"] = api.describe_422(error.detail)
    else:
        st.session_state["profile_error"] = str(error)


def save_name(before: str) -> None:
    """On Enter, or when the field loses focus: PATCH the name if it changed."""
    name = st.session_state.get("profile_name", "").strip()
    if name == before:
        return
    try:
        api.update_profile({"display_name": name})
    except api.BackendError as error:
        profile_problem(error)
    else:
        st.session_state["notice"] = "Profile saved."


def pick_picture(profile: api.Profile, avatar: str) -> None:
    if avatar == profile["avatar"]:
        return  # already the one: nothing to send
    if write(api.update_profile, {"avatar": avatar}) is not None:
        st.rerun()


def profile_menu(profile: api.Profile) -> None:
    """The account row at the bottom of the sidebar: avatar, name, chevron.
    Inside, every change saves at once; there is no Save button."""
    label = f"![]({api.image_uri(USER_AVATAR)}) {plain(profile['display_name'])}"
    with st.popover(label, key="profile_menu", width="stretch"):
        st.text_input(
            "Display name",
            value=profile["display_name"],
            key="profile_name",
            on_change=save_name,
            args=(profile["display_name"],),
        )
        if problem := st.session_state.pop("profile_error", None):
            st.error(plain(problem))
        st.markdown("Avatar")
        chosen = selected_avatar(profile)
        with st.container(
            key="profile-tiles",
            horizontal=True,
            horizontal_alignment="center",
            gap="small",
        ):
            for avatar, (name, src) in PROFILE_AVATARS.items():
                label = f"{name} (selected)" if avatar == chosen else name
                if st.button(
                    f"![{label}]({src})",
                    key=f"profile_pick_{avatar}",
                    type="primary" if avatar == chosen else "tertiary",
                ):
                    pick_picture(profile, avatar)


def draft_title(draft: dict) -> str:
    """The draft's title for the sidebar, or "New negotiation" before it has
    one (the draft is the page's own data, kept on the backend)."""
    answers = draft.get("answers")
    title = answers.get("title") if isinstance(answers, dict) else None
    return title if isinstance(title, str) and title else "New negotiation"


def appearance_theme() -> str:
    return "dark" if st.query_params.get("theme") == "dark" else "light"


def change_theme() -> None:
    st.query_params["theme"] = st.session_state["appearance_theme"]


def appearance_menu() -> None:
    with st.popover("Appearance", icon=":material/palette:", width="stretch"):
        st.pills(
            "Color mode",
            ["light", "dark"],
            default=appearance_theme(),
            required=True,
            format_func=str.title,
            key="appearance_theme",
            on_change=change_theme,
        )


def home_background() -> None:
    mode = appearance_theme()
    source = f"app/static/backgrounds/{MODE_BACKGROUNDS[mode]}"
    surface = "#302941" if mode == "dark" else "#FFF0E3"
    st.html(
        f"""<style>
        .st-key-overview-header {{
            --home-surface: {surface};
            background-image: linear-gradient(90deg, {surface} 22%,
                {surface} 36%, {surface}E8 52%, {surface}00 79%), url("{source}");
        }}
        @media (max-width: 800px) {{
            .st-key-overview-header {{
                background-image: linear-gradient(145deg, {surface} 25%,
                    {surface}F2 47%, {surface}CC 66%, {surface}38 100%),
                    url("{source}");
                background-position: right bottom;
            }}
        }}
        </style>"""
    )


def sidebar(scenarios, summaries, screen: str, open_id, profile, draft) -> None:
    with st.sidebar:
        with st.container(key="logo"):
            brand_logo()
        if st.button(
            "Overview",
            icon=":material/home:",
            key="nav_overview",
            type="primary" if screen == "overview" else "tertiary",
            width="stretch",
        ):
            st.session_state.pop("setup", None)  # the draft stays on the backend
            open_screen()
        if st.button(
            "New negotiation",
            icon=":material/add:",
            key="nav_new",
            type="primary" if screen == "new" and draft is None else "tertiary",
            width="stretch",
        ):
            open_new()
        appearance_menu()
        if profile is not None:
            profile_menu(profile)
        with st.container(key="nav-heading"):
            st.caption("Your negotiations")
        if draft is not None:
            with st.container(key="nav-draft"):
                if st.button(
                    plain(f"Draft: {draft_title(draft)}"),
                    icon=":material/edit_note:",
                    key="nav_draft",
                    type="primary" if screen == "new" else "tertiary",
                    width="stretch",
                ):
                    continue_draft(draft)
        for scenario in scenarios:  # the backend's order: newest first
            sid = scenario["id"]
            with st.container(key=f"nav-entry-{sid}"):
                with st.container(horizontal=True, vertical_alignment="center"):
                    with st.container(width="stretch"):
                        if st.button(
                            plain(scenario["title"]),
                            key=f"nav_scenario_{sid}",
                            type="primary" if sid == open_id else "tertiary",
                            width="stretch",
                        ):
                            open_screen(scenario=sid)
                    with st.container(width="content"):
                        delete_negotiation_button(
                            scenario, key=f"delete_nav_{sid}", sidebar=True
                        )
                ready = summaries[sid]["ready_steps"]
                line = plain(f"{fmt_day(scenario['meeting_at'])} · {ready} of 4 ready")
                if scenario.get("is_example"):
                    line += " :gray-badge[Example]"
                st.caption(line)
        if api.analytics_enabled():
            st.caption(ANALYTICS_NOTE)


# --- 1) Overview ---


def next_up(scenarios: list[api.Scenario]) -> api.Scenario:
    """The nearest future meeting, else the newest. By date only, never results.
    Examples are picked only when there is nothing but examples."""
    own = [s for s in scenarios if not s.get("is_example")]
    scenarios = own or scenarios
    future = [
        s for s in scenarios if s["meeting_at"] and api.is_future(s["meeting_at"], TZ)
    ]
    if future:
        return min(future, key=lambda s: api.local_time(s["meeting_at"], TZ))
    return max(scenarios, key=lambda s: s["id"])


SCENARIO_GUIDES = {
    "JOB_TERMS": ("work", "Explain what you bring and ask for better terms."),
    "PURCHASE": ("sell", "Make a counteroffer and decide when to walk away."),
    "FREELANCE": ("design_services", "Discuss your rate and trade across terms."),
    "OTHER": ("forum", "State what matters to you and explore a workable agreement."),
}


def home_learning_steps() -> None:
    lessons = (
        (
            "target",
            "Choose a scenario",
            "Pick a real-life situation, like asking for a raise or buying a car.",
        ),
        (
            "forum",
            "Practise a response",
            "Try an opening, ask a question, or make a counteroffer.",
        ),
        (
            "insights",
            "Reflect on the outcome",
            "Compare the terms with your goals and decide what to try next.",
        ),
    )
    for index, (icon, title, description) in enumerate(lessons, 1):
        with st.container(horizontal=True, key=f"home-learning-step-{index}"):
            mark = ("", " scenario-mark-purchase", " scenario-mark-freelance")
            st.html(
                f'<span class="scenario-mark{mark[index - 1]}" '
                f'aria-hidden="true">{icon}</span>',
                width=48,
            )
            with st.container(width="stretch"):
                st.markdown(f"**{index}. {title}**")
                st.markdown(description)


def home_start(upcoming: api.Scenario | None) -> None:
    label = (
        plain(f"Start practising · {upcoming['title']}")
        if upcoming is not None
        else "Create a scenario"
    )
    if st.button(
        label,
        icon=":material/arrow_forward:",
        key="overview_practise",
        type="primary",
    ):
        if upcoming is not None:
            open_screen(scenario=upcoming["id"])
        else:
            open_new()


def home_progress(scenario: api.Scenario, summary: api.Summary) -> None:
    with st.container(border=True, key="home-progress"):
        st.subheader("Your progress")
        if summary["tries"]:
            st.caption(
                plural(
                    summary["tries"],
                    "1 practice attempt",
                    f"{summary['tries']} practice attempts",
                )
                + " for this scenario"
            )
        else:
            st.caption("Start with one conversation and build from there.")
        ready = summary["ready_steps"]
        st.progress(ready / 4, text=f"{ready} of 4 steps complete for this scenario")
        with st.expander("Preparation checklist"):
            for n, (done, words, why) in enumerate(step_words(summary)):
                show_step(n, done, words, why)
        show_best_result(scenario, summary)


def overview(scenarios: list[api.Scenario], summaries: dict, draft, profile) -> None:
    upcoming = next_up(scenarios) if scenarios else None
    titles = {scenario["id"]: scenario["title"] for scenario in scenarios}
    latest = None
    if any(summary["tries"] for summary in summaries.values()):
        latest = load(
            "Finding your saved practice…", api.latest_active_attempt, scenarios
        )

    home_background()
    with (
        st.container(border=True, key="overview-header"),
        st.container(key="home-copy"),
    ):
        name = profile["display_name"]
        if name != "You":
            st.caption(plain(f"Welcome, {name}"))
        st.title(BRAND_TAGLINE)
        st.markdown(BRAND_DESCRIPTION)
        with st.container(horizontal=True, key="home-actions"):
            home_start(upcoming)
            if latest is not None:
                title = titles[latest["scenario_id"]]
                if st.button(
                    plain(f"Continue practice · {title}"), key="overview_resume"
                ):
                    open_screen(attempt=latest["id"])
            if draft and st.button(
                plain(f"Continue setup · {draft_title(draft)}"), key="overview_draft"
            ):
                continue_draft(draft)
        with (
            st.container(key="home-guide"),
            st.expander("How it works", icon=":material/menu_book:"),
        ):
            home_learning_steps()

    if upcoming is None:
        st.info(NO_SCENARIOS)
    else:
        if not upcoming.get("is_example"):
            st.caption("Open a negotiation below to practise, or start a new one.")
        summary = summaries[upcoming["id"]]
        with st.container(key="home-dashboard"):
            progress, featured = st.columns([0.9, 1.55], gap="medium")
            with progress:
                home_progress(upcoming, summary)
            with featured:
                scenario_card(upcoming, summary, True)
        remaining = [scenario for scenario in scenarios if scenario is not upcoming]
        if remaining:
            st.header("Explore more scenarios")
        for start in range(0, len(remaining), 3):
            columns = st.columns(3)
            for column, scenario in zip(
                columns, remaining[start : start + 3], strict=False
            ):
                with column:
                    scenario_card(scenario, summaries[scenario["id"]], False)
    if st.button("Create your own scenario", icon=":material/add:", key="overview_new"):
        open_new()


def example_pill(scenario: api.Scenario) -> None:
    """The examples added on first start say so (from the backend's flag)."""
    if scenario.get("is_example"):
        st.badge("Example", icon=":material/school:", color="gray")


def scenario_card(scenario: api.Scenario, summary: api.Summary, featured: bool) -> None:
    sid = scenario["id"]
    kind = scenario["kind"]
    icon, objective = SCENARIO_GUIDES[kind]
    difficulty = DIFFICULTY_LABELS[scenario["difficulty"]]
    with st.container(border=True, key=f"card-{sid}"):
        if featured:
            st.badge(
                "Try an example" if scenario.get("is_example") else "Next up",
                icon=":material/star:",
                color="orange",
            )
            text, art = st.columns([2, 1], vertical_alignment="center")
            with art:
                asset = MODE_SCENARIO_ART[appearance_theme()]
                st.html(
                    '<img class="scenario-art" alt="" '
                    f'src="/app/static/illustrations/{asset}">'
                )
        else:
            text = st.container()
        with text:
            if not featured:
                st.html(
                    f'<span aria-hidden="true" class="scenario-mark '
                    f'scenario-mark-{kind.lower()}">{icon}</span>'
                )
            st.caption(plain(f"{kind_name(scenario)} · {difficulty}"))
            with st.container(horizontal=True, vertical_alignment="center"):
                st.subheader(plain(scenario["title"]), anchor=False)
                delete_negotiation_button(scenario, key=f"delete_card_{sid}")
            st.markdown(objective)
            if scenario["meeting_at"]:
                st.caption(plain(f"Meeting {fmt_day(scenario['meeting_at'])}"))
            if not featured and (summary["tries"] or not scenario.get("is_example")):
                ready = summary["ready_steps"]
                st.progress(ready / 4, text=f"{ready} of 4 steps complete")
            example_pill(scenario)
            if st.button(
                plain(f"Open {scenario['title']}"),
                key=f"open_room_{sid}",
                type="primary" if featured else "secondary",
            ):
                open_screen(scenario=sid)


def show_best_result(scenario: api.Scenario, summary: api.Summary) -> None:
    best = summary["best"][0] if summary["best"] else None
    if best is None or best["value"] is None:
        return
    first = scenario["items"][0]
    unit = unit_of(first)
    value = best["value"]
    with st.expander("Your best result so far"):
        words = "above your floor" if best["above_floor"] else "below your floor"
        st.markdown(plain(f"{first['name']}: {fmt_value(value, unit)} · {words}"))
        st.html(
            bar_html(
                aria=f"{numbers_aria(first)}, best {aria_value(value, unit)}",
                start=first["start_value"],
                end=first["target_value"],
                floor=first["walk_away_value"],
                fill_to=value,
                current=value,
            )
        )
        legend(
            unit,
            start=first["start_value"],
            floor=first["walk_away_value"],
            target=first["target_value"],
            dot=("Best", value),
        )


# --- 2) New negotiation: the set-up chat ---

# The next question after each one (item loops and labels are handled in answer).
NEXT_STEP = {
    "title": "counterpart",
    "counterpart": "kind",
    "kind": "item_name",
    "kind_label": "item_name",
    "item_name": "unit",
    "unit": "direction",
    "unit_label": "direction",
    "direction": "start",
    "start": "target",
    "target": "floor",
    "more": "date",
    "date": "draft",
}
QUESTIONS = {
    "title": "Let's set this up together. What are you negotiating? Give it a "
    "short name, like 'Raise talk' or 'Tutoring price'.",
    "counterpart": "Who's on the other side?",
    "kind": "What kind of negotiation is it?",
    "kind_label": "What would you call it?",
    "unit": "What kind of number is it?",
    "unit_label": "What do you measure it in?",
    "direction": "Is a higher number better for you?",
    "start": "What is it now?",
    "target": "And the number you're aiming for?",
    "floor": "One more, and it's the one most people skip: what's the least you'd "
    "accept? Below it, you'd rather walk away.",
    "more": "Anything else on the table?",
    "date": "When is the real conversation?",
    "draft": "Here's what you'll walk in with. Change anything in place, then "
    "create it.",
}
FLOOR_CAPTION = "Your floor stays private. You'll see it on the track while you talk."
LONG_NAME = "That's a bit long for a name. Keep it, or shorten it?"
LONG_NAME_AT = 40  # characters; the backend allows 120
KEEP_IT, SHORTEN_IT = "Keep it", "Shorten it"
CHANGE_ANSWER = "Change this answer"
OTHER_PILL = "Other…"
LABEL_PILL = "label:"  # pill code prefix for a label from GET /labels
SETUP_UNIT_WORDS = {
    "CURRENCY": "Money (a price, a salary)",
    "DAYS": "Days",
    "HOURS": "Hours",
    "PERCENT": "Percent",
    "COUNT": "A count",
}
SETUP_DIRECTION_WORDS = {
    "MORE": "Higher is better (like a salary)",
    "LESS": "Lower is better (like a price you pay)",
}
STATIC_CHOICES = {
    "direction": SETUP_DIRECTION_WORDS,
    "more": {"ADD": "Add another", "DONE": "That's it"},
}
# kind and unit: (the "Other…" code, pill words, GET /labels list, POST /labels
# kind, the built-in words a typed label is compared with)
LABELLED = {
    "kind": ("OTHER", KIND_LABELS, "kind_labels", "kind", KIND_LABELS),
    "unit": ("CUSTOM", SETUP_UNIT_WORDS, "unit_labels", "unit", UNIT_LABELS),
}
LABEL_STEPS = {"kind_label": "kind", "unit_label": "unit"}
ITEM_STEPS = ["item_name", "unit", "direction", "start", "target", "floor"]
ITEM_FIELDS = {
    "item_name": "name",
    "direction": "direction",
    "start": "start_value",
    "target": "target_value",
    "floor": "walk_away_value",
}
NUMBER_STEPS = {"start", "target", "floor"}
CHECKED_STEPS = {"target", "floor"}  # POST /items/check before moving on
TEXT_STEPS = {"title", "counterpart", "item_name", "kind_label", "unit_label"}
FIELD_STEPS = {
    "title": "title",
    "counterpart": "counterpart",
    "kind": "kind",
    "kind_label": "kind",
    "name": "item_name",
    "unit": "unit",
    "unit_label": "unit",
    "direction": "direction",
    "start_value": "start",
    "target_value": "target",
    "walk_away_value": "floor",
    "meeting_at": "date",
}
MAX_SETUP_ITEMS = 3
FIRST_ITEM = (
    "What exactly are you trying to agree on? For example a price, a salary, "
    "an hourly rate, days off."
)
NEXT_ITEM = "What's the next thing you want to agree on?"
# Suggestions under the item question, by kind (OTHER has none).
ITEM_SUGGESTIONS = {
    "JOB_TERMS": ["Salary", "Days off", "Remote days", "Bonus"],
    "PURCHASE": ["Price", "Warranty months", "Delivery days"],
    "FREELANCE": ["Hourly rate", "Project price", "Deadline days"],
}
OTHER_SHOWN = "Other"  # your message after choosing "Other…"
SETUP_TIP = (
    "Tip: use Manage saved arguments to turn your own points into quick replies."
)
RESUME = "Continue your draft or start over?"
TOO_LONG_FOR_DRAFT = (
    "This set-up is too long to keep as a draft. It stays here until you leave "
    "the page."
)
EDIT_KEYS = (
    "setup_edit_text",
    "setup_edit_choice",
    "setup_edit_label",
    "setup_edit_date",
    "setup_edit_time",
    "setup_edit_no_date",
)
DRAFT_KEYS = (
    "draft_title",
    "draft_counterpart",
    "draft_kind",
    "draft_kind_label",
    "draft_items",
)


def new_setup() -> dict:
    return {
        "step": "title",
        "item": 0,
        "answers": {
            "items": [{}],
            "kind_label": "",
            "meeting_at": None,
            "meeting_text": None,
        },
        "log": [],
        "asked": None,
        "confirm": None,  # a pending "Did you mean …?" or long-name question
        "resume": None,  # where to go back to after re-asking a fixed answer
        "editing": None,  # the ref of the answer open in the pencil editor
        "draft_errors": {},  # item index -> the backend's sentence
        "history": [],  # snapshots before each step, for Undo
    }


def question(state: dict) -> str:
    if state["step"] == "item_name":
        return FIRST_ITEM if state["item"] == 0 else NEXT_ITEM
    return QUESTIONS[state["step"]]


def item_suggestions(state: dict) -> list[str]:
    """The names offered for this kind, without names earlier items have."""
    used = {
        str(item.get("name", "")).casefold()
        for n, item in enumerate(state["answers"]["items"])
        if n != state["item"]
    }
    names = ITEM_SUGGESTIONS.get(state["answers"].get("kind", ""), [])
    return [name for name in names if name.casefold() not in used]


def ask(state: dict) -> None:
    """Add the current question to the chat once. The marker is a list, so it
    reads the same after the draft's JSON round trip."""
    marker = [state["step"], state["item"]]
    if state["asked"] is not None and list(state["asked"]) == marker:
        return
    caption = FLOOR_CAPTION if state["step"] == "floor" else None
    state["log"].append(
        {"role": "coach", "text": question(state), "caption": caption, "ref": None}
    )
    state["asked"] = marker


def say(state: dict, role: str, text: str, ref: str | None = None) -> None:
    state["log"].append({"role": role, "text": text, "caption": None, "ref": ref})


def ref_of(step: str, item: int) -> str | None:
    """Which answer a step fills: "title", "kind", "date", or "<step>:<item>".
    "more" is not an answer that can be changed."""
    step = LABEL_STEPS.get(step, step)
    if step == "more":
        return None
    return f"{step}:{item}" if step in ITEM_STEPS else step


def parse_ref(ref: str) -> tuple[str, int]:
    step, _, item = ref.partition(":")
    return step, int(item) if item else 0


def set_answer_text(state: dict, ref: str, text: str) -> None:
    """The chat shows an answer as it is now, after a change in place."""
    for entry in state["log"]:
        if entry.get("ref") == ref:
            entry["text"] = text


def reset_draft_widgets() -> None:
    """Draft inputs start again from the answers (after Undo or a pencil edit)."""
    for key in DRAFT_KEYS:
        st.session_state.pop(key, None)


# What Undo restores: everything a step can change.
SNAPSHOT = ("step", "item", "answers", "log", "asked", "confirm", "resume")


def clone(value):
    """A deep copy of the set-up's plain data (dicts, lists, tuples, scalars)."""
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(clone(v) for v in value)
    return value


def remember(state: dict) -> None:
    """Keep the set-up as it is before a step, so Undo can go back to it."""
    state.setdefault("history", []).append({k: clone(state[k]) for k in SNAPSHOT})


def undo(state: dict) -> None:
    """Back exactly one step: that question is open again with its input, and
    the answer (or the change) and everything after it are gone."""
    state.update(state["history"].pop())
    state["editing"] = None
    state["draft_errors"] = {}
    reset_draft_widgets()


def reask(state: dict, typed: str, sentence: str) -> None:
    """Show what was typed and why it can't be used, then ask again."""
    remember(state)
    say(state, "you", typed)
    say(state, "coach", sentence)
    state["asked"] = None
    st.rerun()


def choice_options(step: str, labels: api.Labels, current=None) -> dict[str, str]:
    """Pill codes and their words; kind and unit add earlier labels and Other…
    `current` is an answer (code, label) whose label must be offered too."""
    if step in STATIC_CHOICES:
        return STATIC_CHOICES[step]
    other, words, listed, _, _ = LABELLED[step]
    names = list(labels[listed])
    if current and current[1] and current[1] not in names:
        names.append(current[1])
    earlier = {f"{LABEL_PILL}{label}": label for label in names}
    return {**words, **earlier, other: OTHER_PILL}


def choice_value(step: str, code: str):
    """kind and unit answers are (code, label); "Other…" has no label yet."""
    if step not in LABELLED:
        return code
    other = LABELLED[step][0]
    if code.startswith(LABEL_PILL):
        return (other, code.removeprefix(LABEL_PILL))
    return (code, "")


def choice_code(step: str, value) -> str:
    """The pill for an answer: the reverse of choice_value."""
    if step not in LABELLED:
        return value
    code, label = value
    return f"{LABEL_PILL}{label}" if label else code


def shown_answer(step: str, value) -> str:
    """An answer in the user's words, as the chat shows it."""
    step = LABEL_STEPS.get(step, step)
    if step in LABELLED:
        code, label = value
        return label or LABELLED[step][1].get(code, OTHER_PILL)
    if step in STATIC_CHOICES:
        return STATIC_CHOICES[step][value]
    if step in NUMBER_STEPS:
        return fmt_number(value)
    if step == "date":
        return value[1] or "No date yet"
    return str(value)


def answer_value(state: dict, step: str, item: int):
    """The current answer for a step (the reverse of store())."""
    answers = state["answers"]
    current = answers["items"][item]
    if step == "kind":
        return (answers["kind"], answers.get("kind_label", ""))
    if step == "unit":
        return (current["unit"], current.get("unit_label", ""))
    if step in ITEM_FIELDS:
        return current[ITEM_FIELDS[step]]
    if step == "date":
        return (answers["meeting_at"], answers["meeting_text"])
    return answers[step]


def store(answers: dict, step: str, item: int, value) -> None:
    step = LABEL_STEPS.get(step, step)
    current = answers["items"][item]
    if step == "kind":
        answers["kind"], answers["kind_label"] = value
    elif step == "unit":
        current["unit"], label = value
        if label:
            current["unit_label"] = label
        else:
            current.pop("unit_label", None)
    elif step in ITEM_FIELDS:
        current[ITEM_FIELDS[step]] = value
    elif step == "date":
        answers["meeting_at"], answers["meeting_text"] = value
    elif step != "more":
        answers[step] = value


def answer(state: dict, value, shown: str, ref_entry: int | None = None) -> None:
    """Keep an answer and move on. Its message gets the pencil, unless
    `ref_entry` names an earlier message that shows the answer itself."""
    remember(state)
    state["confirm"] = None
    step, item = state["step"], state["item"]
    store(state["answers"], step, item, value)
    ref = ref_of(step, item)
    for entry in state["log"]:  # only the newest answer to a question is changed
        if ref is not None and entry.get("ref") == ref:
            entry["ref"] = None
    if ref_entry is not None:
        state["log"][ref_entry]["ref"] = ref
        say(state, "you", shown)
    else:
        say(state, "you", shown, ref=ref)

    if step == "floor" and not state["resume"]:
        full = len(state["answers"]["items"]) >= MAX_SETUP_ITEMS
        state["step"] = "date" if full else "more"
    elif state["resume"]:
        continue_after_fix(state, step, item)
    elif step == "more" and value == "ADD":
        state["answers"]["items"].append({})
        state["item"] += 1
        state["step"] = "item_name"
    else:
        state["step"] = NEXT_STEP[step]
    reset_draft_widgets()


def setup_item(item: dict) -> api.ItemIn:
    """An item as the backend takes it: unit_label only for CUSTOM."""
    fields = ["name", "unit", "direction", "start_value", "target_value"]
    out = {k: item[k] for k in fields if k in item}
    if item.get("unit") == "CUSTOM":
        out["unit_label"] = item.get("unit_label", "")
    if "walk_away_value" in item:
        out["walk_away_value"] = item["walk_away_value"]
    return out


def culprit(error: dict, item: dict) -> str:
    """The question whose answer an /items/check error is about."""
    loc = [part for part in error.get("loc", []) if part != "body"]
    if loc:
        return FIELD_STEPS.get(str(loc[-1]), "target")
    kind = error.get("type")
    if kind == "floor_out_of_range":
        return "floor"
    if kind == "percent_over_100" and item.get("start_value", 0) > 100:
        return "start"
    return "target"


def item_problem(item: dict) -> tuple[str, str] | None:
    """POST /items/check on a whole item: None, or (question, sentence). Not
    sent before the start and the target are known; a missing floor counts as
    the start."""
    if "start_value" not in item or "target_value" not in item:
        return None
    probe = dict(item)
    probe.setdefault("walk_away_value", item["start_value"])
    try:
        with st.spinner("Checking…"):
            api.check_item(setup_item(probe))
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        return culprit(first, probe), api.check_sentence(first)
    except api.BackendError as error:
        return "", str(error)
    return None


def reopen(state: dict, step: str, item: int, sentence: str) -> None:
    """Ask an earlier question again (with why), then come back here."""
    if not state["resume"]:
        state["resume"] = {"step": state["step"], "item": state["item"]}
    state["step"], state["item"] = step, item
    if sentence:
        say(state, "coach", sentence)
    state["asked"] = None


def continue_after_fix(state: dict, step: str, item: int) -> None:
    """After a re-asked answer: check its item once more, then go back."""
    if LABEL_STEPS.get(step, step) in ITEM_STEPS:
        problem = item_problem(state["answers"]["items"][item])
        if problem is not None and problem[0]:
            reopen(state, problem[0], item, problem[1])
            return
    resume, state["resume"] = state["resume"], None
    state["step"], state["item"] = resume["step"], resume["item"]
    state["asked"] = None


def check_number(state: dict, number: float, typed: str) -> None:
    """After the target and after the floor: POST /items/check. A 422 is said
    in the backend's words and the same question is asked again."""
    step = state["step"]
    item = dict(state["answers"]["items"][state["item"]])
    item[ITEM_FIELDS[step]] = number
    if step == "target":  # the floor comes next; the start is always a valid one
        item["walk_away_value"] = item.get("start_value", number)
    try:
        with st.spinner("Checking…"):
            api.check_item(setup_item(item))
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        reask(state, typed, api.check_sentence(first))
    except api.BackendError as error:
        reask(state, typed, str(error))


def save_label(step: str, text: str) -> str | None:
    """POST /labels for a confirmed kind or unit name. None, or a sentence."""
    kind = LABELLED[LABEL_STEPS.get(step, step)][3]
    try:
        with st.spinner("Saving…"):
            api.save_label(kind, text)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        return api.check_sentence({"msg": first.get("msg", "is not valid")})
    except api.BackendError as error:
        return str(error)
    return None


def label_value(step: str, typed: str, labels: api.Labels):
    """A typed kind or unit name, and the existing word it may have meant."""
    other, _, listed, _, near_words = LABELLED[LABEL_STEPS[step]]
    by_word = {word: (code, "") for code, word in near_words.items()}
    by_word.update({label: (other, label) for label in labels[listed]})
    match = api.closest_label(typed, list(by_word))
    meant = None if match is None else (match, by_word[match])
    return (other, typed), meant


def confirm_pills(state: dict, n: int):
    """The pending question's pills. Returns (value, shown) once answered."""
    confirm = state["confirm"]
    if confirm["type"] == "long":
        options = [KEEP_IT, SHORTEN_IT]
    else:
        options = [f"Yes, {confirm['match']}", f"No, keep {confirm['typed']}"]
    picked = st.pills(
        "Choose one",
        options,
        format_func=plain,
        label_visibility="collapsed",
        key=f"setup_confirm_{state['step']}_{n}",
    )
    if picked is None:
        return None
    # answer() clears the pending question after Undo's snapshot keeps it.
    if confirm["type"] == "long":
        return (confirm["typed"], picked)
    if picked == options[0]:
        return (tuple(confirm["meant"]), picked)
    return ((LABELLED[LABEL_STEPS[state["step"]]][0], confirm["typed"]), picked)


def back_to_field(state: dict, error: dict) -> None:
    """After a 422 at Create, go back to the question that owns the field;
    once answered, the draft card is back."""
    loc = [part for part in error.get("loc", []) if part != "body"]
    item = next((part for part in loc if isinstance(part, int)), 0)
    field = loc[-1] if loc else "title"
    if isinstance(field, int):  # an error on a whole item
        floor = error.get("type") == "floor_out_of_range"
        field = "walk_away_value" if floor else "target_value"
    if field == "items":
        field = "name"
    step = FIELD_STEPS.get(str(field), "title")
    state["resume"] = {"step": "draft", "item": 0}
    state["step"] = step
    state["item"] = item if step in ITEM_STEPS else 0
    state["asked"] = None


def create_from_setup(state: dict) -> None:
    answers = state["answers"]
    try:
        with st.spinner("Saving…"):
            created = api.create_scenario(
                title=answers["title"],
                counterpart=answers["counterpart"],
                kind=answers["kind"],
                kind_label=answers.get("kind_label", ""),
                items=[setup_item(item) for item in answers["items"]],
                meeting_at=answers["meeting_at"],
            )
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        say(state, "coach", f"{api.describe_422([first])} Let's fix that.")
        back_to_field(state, first)
        st.rerun()
    except api.BackendError as error:
        say(state, "coach", str(error))
        st.rerun()
    else:
        drop_setup()
        try:
            with st.spinner("Saving…"):
                api.delete_draft()  # a 404 is fine: there is nothing to delete
        except api.BackendUnavailable as error:
            backend_down(error)
        except api.BackendError:
            pass  # the negotiation exists; a leftover draft can be discarded
        start_first_try(created)


def start_first_try(created: api.Scenario) -> None:
    """After Create: start a try and open the practice chat with the tip. If
    the try can't be started, the room opens and says why."""
    created_notice = f"Created “{created['title']}”."
    try:
        with st.spinner("Saving…"):
            new_try = api.create_attempt(created["id"])
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        st.session_state["alert"] = str(error)
        open_screen(created_notice, scenario=created["id"])
    else:
        st.session_state[f"tip_{new_try['id']}"] = True
        open_screen(f"{created_notice} {NEW_TRY}", attempt=new_try["id"])


# --- the pencil: change one answer in place ---


def read_editor(state: dict, step: str, item: int, labels: api.Labels):
    """Draw the editor for one answer, prefilled. Returns (value, shown,
    typed label) on Save, "cancel" on Cancel, a sentence when the input can't
    be used, or None."""
    current = answer_value(state, step, item)
    value, shown, problem, typed_label = None, None, None, False
    if step in LABELLED or step in STATIC_CHOICES:
        options = choice_options(step, labels, current if step in LABELLED else None)
        picked = st.pills(
            CHANGE_ANSWER,
            list(options),
            default=choice_code(step, current),
            required=True,
            format_func=lambda code: plain(options[code]),
            key="setup_edit_choice",
        )
        value = choice_value(step, picked)
        if step in LABELLED and value == (LABELLED[step][0], ""):
            typed = st.text_input(
                QUESTIONS[f"{step}_label"], key="setup_edit_label"
            ).strip()
            value, shown, typed_label = (value[0], typed), typed, True
            if not typed:
                problem = "Type a name for it, or pick another option."
        shown = shown or shown_answer(step, value)
    elif step == "date":
        meeting = current[0]
        local = api.local_time(meeting, TZ) if meeting else None
        day_col, time_col, none_col = st.columns(
            [2, 1.4, 1.4], vertical_alignment="bottom"
        )
        day = day_col.date_input(
            "Date", value=local.date() if local else "today", key="setup_edit_date"
        )
        at = time_col.time_input(
            "Time", value=local.time() if local else "09:00", key="setup_edit_time"
        )
        if none_col.checkbox(
            "No date yet", value=meeting is None, key="setup_edit_no_date"
        ):
            value, shown = (None, None), "No date yet"
        else:
            text = f"{day:%a} {day.day} {day:%b}, {at:%H:%M}"
            value, shown = (api.to_utc_iso(day, at, TZ), text), text
    else:
        prefill = fmt_number(current) if step in NUMBER_STEPS else str(current)
        typed = st.text_input(CHANGE_ANSWER, value=prefill, key="setup_edit_text")
        typed = typed.strip()
        if step in NUMBER_STEPS:
            value = parse_number(typed)
            shown = None if value is None else fmt_number(value)
            if value is None:
                problem = NOT_A_NUMBER.format(typed=typed)
        else:
            value, shown = typed, typed
            if not typed:
                problem = "Type an answer, or press Cancel."
    with st.container(horizontal=True):
        save = st.button("Save", key="setup_edit_save", type="primary")
        cancel = st.button("Cancel", key="setup_edit_cancel")
    if cancel:
        return "cancel"
    if not save:
        return None
    if problem:
        return problem
    return value, shown, typed_label


def apply_edit(
    state: dict, step: str, item: int, value, shown: str, typed_label: bool
) -> str | None:
    """Save a changed answer. Returns a sentence when it can't be saved (shown
    under the editor); a later answer it makes invalid is asked again."""
    reopen_at = None
    if step in ITEM_STEPS:
        candidate = clone(state["answers"])
        store(candidate, step, item, value)
        problem = item_problem(candidate["items"][item])
        if problem is not None:
            where, sentence = problem
            if not where or ITEM_STEPS.index(where) <= ITEM_STEPS.index(step):
                return sentence  # this answer itself: nothing is saved
            reopen_at = (where, sentence)
    if step in LABELLED and value[0] == LABELLED[step][0] and typed_label:
        problem = save_label(step, value[1])
        if problem:
            return problem
    remember(state)
    store(state["answers"], step, item, value)
    set_answer_text(state, ref_of(step, item), shown)
    state["editing"] = None
    state["draft_errors"] = {}
    reset_draft_widgets()
    if reopen_at is not None:
        reopen(state, reopen_at[0], item, reopen_at[1])
    return None


def answer_editor(state: dict, ref: str, labels: api.Labels) -> None:
    step, item = parse_ref(ref)
    with st.container(key="setup-editor"):
        result = read_editor(state, step, item, labels)
        if result == "cancel":
            state["editing"] = None
            st.rerun()
        elif isinstance(result, str):
            st.error(plain(result))
        elif result is not None:
            problem = apply_edit(state, step, item, *result)
            if problem:
                st.error(plain(problem))
            else:
                st.rerun()


# --- the draft card: every value editable in place ---


def draft_rows(answers: dict) -> list[dict]:
    return [
        {
            "Item": item["name"],
            "Unit": item.get("unit_label") or UNIT_LABELS.get(item["unit"], ""),
            "Now": item["start_value"],
            "Your floor": item["walk_away_value"],
            "Your target": item["target_value"],
        }
        for item in answers["items"]
    ]


DRAFT_COLUMNS = {
    "Item": "name",
    "Now": "start_value",
    "Your floor": "walk_away_value",
    "Your target": "target_value",
}
DRAFT_STEPS = {
    "name": "item_name",
    "start_value": "start",
    "walk_away_value": "floor",
    "target_value": "target",
}


def draft_items(state: dict) -> None:
    """The items table. A changed row is kept, checked with /items/check once,
    and the backend's sentence is shown under the table on a 422."""
    answers = state["answers"]
    edited = st.data_editor(
        draft_rows(answers),
        key="draft_items",
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        disabled=["Unit"],
        column_config={
            "Item": st.column_config.TextColumn("Item", required=True),
            "Unit": st.column_config.TextColumn("Unit"),
            "Now": st.column_config.NumberColumn(
                "Now", min_value=0, format="localized"
            ),
            "Your floor": st.column_config.NumberColumn(
                "Your floor", min_value=0, format="localized"
            ),
            "Your target": st.column_config.NumberColumn(
                "Your target", min_value=0, format="localized"
            ),
        },
    )
    rows = edited.to_dict("records") if hasattr(edited, "to_dict") else edited
    for index, (row, item) in enumerate(zip(rows, answers["items"], strict=False)):
        changes = {}
        for column, field in DRAFT_COLUMNS.items():
            new = row.get(column)
            if field != "name" and new is not None and new == new:  # not NaN
                new = float(new)
            elif field == "name":
                new = (new or "").strip()
            if new != item[field]:
                changes[field] = new
        if not changes:
            continue
        empty = [  # a cleared cell: None, "" or NaN (NaN != NaN)
            column
            for column, field in DRAFT_COLUMNS.items()
            if field in changes
            and changes[field] in (None, "")
            or field in changes
            and changes[field] != changes[field]
        ]
        if empty:
            state["draft_errors"][index] = f"Item {index + 1}: {empty[0]} is empty."
            continue
        remember(state)
        item.update(changes)
        for field in changes:
            step = DRAFT_STEPS[field]
            set_answer_text(state, ref_of(step, index), shown_answer(step, item[field]))
        problem = item_problem(item)
        if problem is None:
            state["draft_errors"].pop(index, None)
        else:
            state["draft_errors"][index] = f"Item {index + 1}: {problem[1]}"
        st.rerun()  # the chat above shows the new numbers; errors are kept
    for sentence in state["draft_errors"].values():
        st.error(plain(sentence))


def draft_card(state: dict, labels: api.Labels) -> None:
    answers = state["answers"]
    with st.container(border=True, key="draft-card"):
        with st.container(key="label-goal"):
            st.markdown("Your goal")
        title_col, counterpart_col = st.columns(2)
        title = title_col.text_input(
            "Title", value=answers["title"], key="draft_title"
        ).strip()
        counterpart = counterpart_col.text_input(
            "Who's on the other side?",
            value=answers["counterpart"],
            key="draft_counterpart",
        ).strip()
        for step, new in (("title", title), ("counterpart", counterpart)):
            if new and new != answers[step]:
                remember(state)
                answers[step] = new
                set_answer_text(state, step, new)
                st.rerun()  # the chat above was drawn before this change
        current = (answers["kind"], answers.get("kind_label", ""))
        options = choice_options("kind", labels, current)
        picked = st.pills(
            "Kind",
            list(options),
            default=choice_code("kind", current),
            required=True,
            format_func=lambda code: plain(options[code]),
            key="draft_kind",
        )
        kind = choice_value("kind", picked or choice_code("kind", current))
        typed = False
        if kind == ("OTHER", ""):
            label = st.text_input(
                QUESTIONS["kind_label"],
                value=current[1] if current[0] == "OTHER" else "",
                key="draft_kind_label",
            ).strip()
            kind, typed = ("OTHER", label), True
        if kind != current and (kind[0] != "OTHER" or kind[1]):
            problem = save_label("kind", kind[1]) if typed and kind[1] else None
            if problem:
                st.error(plain(problem))
            else:
                remember(state)
                answers["kind"], answers["kind_label"] = kind
                set_answer_text(state, "kind", shown_answer("kind", kind))
                st.rerun()
        draft_items(state)
        st.caption(plain(answers["meeting_text"] or "No date yet"))
        if st.button("Create and start practising", key="setup_create", type="primary"):
            create_from_setup(state)


# --- the set-up screen ---


def typed_answer(state: dict, typed: str, labels: api.Labels):
    """What a typed answer means for this question: (value, shown), or a rerun
    after a re-ask, a "Did you mean", a long-name question or a saved label."""
    step = state["step"]
    if step in NUMBER_STEPS:
        number = parse_number(typed)
        if number is None:
            reask(state, typed, NOT_A_NUMBER.format(typed=typed))
        return number, fmt_number(number)
    if step == "title" and len(typed) > LONG_NAME_AT:
        remember(state)
        say(state, "you", typed)
        say(state, "coach", LONG_NAME)
        state["confirm"] = {"type": "long", "typed": typed}
        st.rerun()
    if step in LABEL_STEPS:
        value, meant = label_value(step, typed, labels)
        if meant is not None:
            remember(state)
            state["confirm"] = {
                "type": "label",
                "typed": typed,
                "match": meant[0],
                "meant": meant[1],
            }
            say(state, "you", typed)
            say(state, "coach", f"Did you mean {meant[0]}?")
            st.rerun()
        problem = save_label(step, typed)
        if problem:
            reask(state, typed, problem)
        return value, typed
    return typed, typed


# --- the draft on the backend: kept after every change ---

# What the draft holds: everything a step can change, and the Undo history.
DRAFT_STATE = (*SNAPSHOT, "history")


def drop_setup() -> None:
    st.session_state.pop("setup", None)
    st.session_state.pop("draft_saved", None)


def draft_state(state: dict) -> dict:
    """The set-up as the draft keeps it (not the open editor or errors)."""
    return {key: clone(state[key]) for key in DRAFT_STATE if key in state}


def is_setup(saved) -> bool:
    """A draft the page can continue: it has answers and a chat log."""
    return (
        isinstance(saved, dict)
        and isinstance(saved.get("answers"), dict)
        and isinstance(saved["answers"].get("items"), list)
        and isinstance(saved.get("log"), list)
    )


def restore_setup(saved: dict) -> dict:
    """A set-up from the backend's draft, with its Undo history."""
    state = new_setup()
    state.update(clone({key: saved[key] for key in DRAFT_STATE if key in saved}))
    st.session_state["draft_saved"] = draft_state(state)
    reset_draft_widgets()
    return state


def keep_draft(state: dict) -> None:
    """PUT /draft when the set-up changed since it was last kept. Before the
    first answer nothing is kept; Undo back to none deletes the draft."""
    state["draft_note"] = None
    snapshot = draft_state(state)
    saved = st.session_state.get("draft_saved")
    if not any(entry["role"] != "coach" for entry in state["log"]):
        if saved is not None:
            delete(api.delete_draft)
            st.session_state["draft_saved"] = None
        return
    if snapshot == saved:
        return
    fitted = api.fit_draft(snapshot)  # the oldest Undo snapshots go first
    if fitted is None:
        state["draft_note"] = TOO_LONG_FOR_DRAFT
        return
    try:
        api.save_draft(fitted)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        state["draft_note"] = str(error)
        return
    st.session_state["draft_saved"] = snapshot


def prepare_setup(state: dict) -> None:
    """Fill in what an older set-up lacks, and ask the current question."""
    for key, default in new_setup().items():
        state.setdefault(key, default)
    ask(state)


def close_discard() -> None:
    st.session_state.pop("discard_open", None)


def confirm_start_over() -> None:
    if st.session_state.get("setup_resume") == "Start over":
        st.session_state.pop("setup_resume", None)
        st.session_state["discard_open"] = "restart"


@st.dialog("Discard this set-up?", on_dismiss=close_discard)
def discard_dialog(*, restart: bool = False) -> None:
    st.markdown("Your answers will be lost. This cannot be undone.")
    with st.container(horizontal=True):
        if st.button("Keep going", key="setup_discard_no"):
            close_discard()
            st.rerun()
        if st.button("Discard", key="setup_discard_yes", type="primary") and delete(
            api.delete_draft
        ):
            close_discard()
            drop_setup()
            if restart:
                st.session_state["setup"] = new_setup()
                st.session_state["notice"] = "Your draft was deleted."
                st.rerun()
            open_screen("Set-up discarded.")


def setup_header() -> None:
    head, note, discard = st.columns([3, 2, 1], vertical_alignment="bottom")
    head.title("New negotiation")
    note.caption("A few questions, then you practise.")
    if discard.button(
        "Discard", icon=":material/delete:", key="setup_discard", type="tertiary"
    ):
        st.session_state["discard_open"] = True
    if st.session_state.get("discard_open"):
        discard_dialog(restart=st.session_state["discard_open"] == "restart")
    st.divider()


def resume_screen(draft: dict) -> None:
    """New negotiation while a draft exists: continue it, or start over."""
    setup_header()
    with st.chat_message("assistant", avatar=api.COACH_AVATAR):
        st.markdown(RESUME)
    picked = st.pills(
        RESUME,
        ["Continue", "Start over"],
        label_visibility="collapsed",
        key="setup_resume",
        on_change=confirm_start_over,
    )
    st.chat_input("Pick one of the options above", key="setup_input", disabled=True)
    if picked == "Continue":
        st.session_state["setup"] = restore_setup(draft)
        st.rerun()


def setup_screen(draft: dict | None) -> None:
    if "setup" not in st.session_state and draft is not None:
        resume_screen(draft)
        return
    state = st.session_state.setdefault("setup", new_setup())
    prepare_setup(state)
    labels = load("Loading your negotiations…", api.get_labels)
    setup_header()
    if state.get("draft_note"):
        st.caption(plain(state["draft_note"]))

    step, n = state["step"], state["item"] + 1
    confirming = state["confirm"] is not None
    can_change = not confirming and state["editing"] is None
    yours = [i for i, entry in enumerate(state["log"]) if entry["role"] != "coach"]
    latest = yours[-1] if yours and state.get("history") else None
    for i, entry in enumerate(state["log"]):
        coach = entry["role"] == "coach"
        avatar = api.COACH_AVATAR if coach else USER_AVATAR
        ref = entry.get("ref")
        with st.chat_message("assistant" if coach else "user", avatar=avatar):
            if ref and can_change:
                ref_step, ref_item = parse_ref(ref)
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.markdown(plain(entry["text"]))
                    if st.button(
                        CHANGE_ANSWER,
                        icon=":material/edit:",
                        key=f"setup_change_{ref_step}_{ref_item + 1}",
                        type="tertiary",
                    ):
                        state["editing"] = ref
                        for key in EDIT_KEYS:
                            st.session_state.pop(key, None)
                        st.rerun()
            else:
                st.markdown(plain(entry["text"]))
            if entry["caption"]:
                st.caption(plain(entry["caption"]))
            if ref and ref == state["editing"]:
                answer_editor(state, ref, labels)
            if i == latest and st.button(
                "Undo", icon=":material/undo:", key="setup_undo", type="tertiary"
            ):
                undo(state)
                st.rerun()

    chosen, ref_entry = None, None
    if confirming:
        chosen = confirm_pills(state, n)
        if chosen and chosen[1] == SHORTEN_IT:
            remember(state)
            state["confirm"] = None
            say(state, "you", SHORTEN_IT)
            state["asked"] = None
            st.rerun()
        if chosen and chosen[1] == KEEP_IT:
            ref_entry = next(  # the long name as the user typed it
                i
                for i in reversed(range(len(state["log"])))
                if state["log"][i]["role"] != "coach"
                and state["log"][i]["text"] == state["confirm"]["typed"]
            )
        elif chosen and state["confirm"]["type"] == "label":
            value = chosen[0]
            if value[0] == LABELLED[LABEL_STEPS[step]][0]:  # a label, not a word
                problem = save_label(step, value[1])
                if problem:
                    state["confirm"] = None
                    reask(state, chosen[1], problem)
    elif step in STATIC_CHOICES or step in LABELLED:
        options = choice_options(step, labels)
        picked = st.pills(
            "Choose one",  # the question itself is in the coach's message
            list(options),
            format_func=lambda code: plain(options[code]),
            label_visibility="collapsed",
            key=f"setup_{step}_{n}",
        )
        if picked and step in LABELLED and picked == LABELLED[step][0]:
            # "Other…": your message says "Other", then the name is asked for.
            remember(state)
            say(state, "you", OTHER_SHOWN)
            state["step"] = f"{step}_label"
            state["asked"] = None
            st.rerun()
        if picked:
            chosen = (choice_value(step, picked), options[picked])
    elif step == "date":
        day_col, time_col, use_col = st.columns(
            [2, 1.4, 1.4], vertical_alignment="bottom"
        )
        day = day_col.date_input("Date", value="today", key="setup_date")
        at = time_col.time_input("Time", value="09:00", key="setup_time")
        if use_col.button("Use this date", key="setup_date_ok", width="stretch"):
            text = f"{day:%a} {day.day} {day:%b}, {at:%H:%M}"
            chosen = ((api.to_utc_iso(day, at, TZ), text), text)
        if st.pills(
            "No date",
            ["No date yet"],
            label_visibility="collapsed",
            key="setup_no_date",
        ):
            chosen = ((None, None), "No date yet")
    elif step == "draft":
        with st.chat_message("assistant", avatar=api.COACH_AVATAR):
            draft_card(state, labels)
    elif step == "item_name" and (names := item_suggestions(state)):
        picked = st.pills(
            "Suggestions",
            names,
            label_visibility="collapsed",
            key=f"setup_item_name_{n}",
        )
        if picked:
            chosen = (picked, picked)

    typing = (step in TEXT_STEPS or step in NUMBER_STEPS) and not confirming
    typed = st.chat_input(
        "Type your answer…" if typing else "Pick one of the options above",
        key="setup_input",
        disabled=not typing,
    )
    if typed and typing and chosen is None:
        chosen = typed_answer(state, typed.strip(), labels)

    if chosen is not None:
        if step in CHECKED_STEPS:
            check_number(state, chosen[0], chosen[1])
        answer(state, chosen[0], chosen[1], ref_entry=ref_entry)
        st.rerun()


# --- 3) The room ---


def close_edit_dialog() -> None:
    st.session_state.pop("new_editable_copy", None)
    for key in [k for k in st.session_state if str(k).startswith("edit_open_")]:
        st.session_state[key] = False


def item_rows(scenario: api.Scenario, locked: bool) -> list[dict]:
    sid = scenario["id"]
    units, directions = list(UNIT_NAMES), list(DIRECTION_LABELS)
    items = []
    terms = scenario["items"]
    if locked:
        st.caption("Read-only terms from this negotiation.")
    if len(terms) > 1:
        st.caption("Choose a term to review." if locked else "Choose a term to edit.")
        panels = st.tabs(
            [f"{n}. {plain(item['name'])}" for n, item in enumerate(terms, 1)]
        )
    else:
        panels = [st.container()]
    for n, (item, panel) in enumerate(zip(terms, panels, strict=True), 1):
        with panel, st.container(border=True, key=f"box-edit-term-{sid}-{n}"):
            st.markdown(f"**{plain(item['name'])}**")
            values = {}
            for col, (label, field, help_text) in zip(
                st.columns(3),
                (
                    ("Starting value", "start_value", "What you have now."),
                    ("Walk-away point", "walk_away_value", "Your limit for accepting."),
                    ("Target", "target_value", "The result you want."),
                ),
                strict=True,
            ):
                values[field] = col.number_input(
                    label,
                    value=float(item[field]),
                    min_value=0.0,
                    disabled=locked,
                    help=help_text,
                    key=f"edit_item_{n}_{field}_{sid}",
                )
            with st.expander(
                "Item name, unit and direction", expanded=item["unit"] == "CUSTOM"
            ):
                name_col, unit_col, direction_col = st.columns(3)
                name = name_col.text_input(
                    "Name",
                    value=item["name"],
                    disabled=locked,
                    key=f"edit_item_{n}_name_{sid}",
                )
                unit = unit_col.selectbox(
                    "Unit",
                    units,
                    index=units.index(item["unit"]),
                    format_func=UNIT_NAMES.get,
                    disabled=locked,
                    key=f"edit_item_{n}_unit_{sid}",
                )
                direction = direction_col.selectbox(
                    "What would improve the deal?",
                    directions,
                    index=directions.index(item["direction"]),
                    format_func=DIRECTION_LABELS.get,
                    disabled=locked,
                    key=f"edit_item_{n}_direction_{sid}",
                )
                unit_label = ""
                if not locked or item["unit"] == "CUSTOM":
                    unit_label = st.text_input(
                        "Custom unit name",
                        value=item.get("unit_label", ""),
                        placeholder="e.g. lessons",
                        help="Only used when Unit is set to Other.",
                        disabled=locked,
                        key=f"edit_item_{n}_unit_label_{sid}",
                    )
        row = {"name": name, "unit": unit, "direction": direction, **values}
        if unit == "CUSTOM":
            row["unit_label"] = unit_label
        items.append(row)
    return items


@st.dialog("Edit negotiation", width="large", on_dismiss=close_edit_dialog)
def edit_dialog(scenario: api.Scenario, locked: bool) -> None:
    sid = scenario["id"]
    meeting = scenario["meeting_at"]
    local = api.local_time(meeting, TZ) if meeting else None
    if locked:
        with st.container(border=True, key="edit-lock"):
            st.markdown(":material/lock: **Some practice settings are locked**")
            st.markdown(
                "The negotiation type, difficulty and numbers are locked "
                "because past tries used those settings. "
                "Make an editable copy to change them."
            )
            st.caption(
                "Settings lock as soon as the first practice starts, so its "
                "results can still be compared with later attempts. You can "
                "still edit the title, the other side, the meeting date and notes."
            )
            st.markdown(
                "**An editable copy is a new, separate negotiation.** It starts "
                "with these settings and talking points, with no practice history. "
                "The original and its practice history stay as they are. "
                "You can keep the suggested title or rename it on the next screen."
            )
            if st.button(
                "Make an editable copy",
                icon=":material/content_copy:",
                key=f"edit_copy_{sid}",
            ):
                copy = write(api.copy_scenario, sid, scenario["difficulty"])
                if copy is not None:
                    close_edit_dialog()
                    st.session_state["new_editable_copy"] = copy["id"]
                    st.session_state[f"edit_open_{copy['id']}"] = True
                    open_screen(f"Created “{copy['title']}”.", scenario=copy["id"])

    with st.form(f"edit_form_{sid}", border=False, enter_to_submit=False):
        if st.session_state.get("new_editable_copy") == sid:
            st.info(
                "You're editing the new negotiation. Keep the suggested title "
                "or enter a different one, then select Save changes."
            )
        title = st.text_input("Title", value=scenario["title"], key=f"edit_title_{sid}")
        with st.expander("Other side, date and notes", expanded=locked):
            counterpart = st.text_input(
                "Who's on the other side?",
                value=scenario["counterpart"],
                key=f"edit_counterpart_{sid}",
            )
            day_col, time_col = st.columns(2)
            day = day_col.date_input(
                "Date", value=local.date() if local else "today", key=f"edit_date_{sid}"
            )
            at = time_col.time_input(
                "Time", value=local.time() if local else "09:00", key=f"edit_time_{sid}"
            )
            no_date = st.checkbox(
                "No date yet", value=local is None, key=f"edit_no_date_{sid}"
            )
            context = st.text_area(
                "Notes", value=scenario["context"], key=f"edit_context_{sid}"
            )
        st.subheader("Practice settings")
        kinds, levels = list(KIND_NAMES), list(DIFFICULTY_LABELS)
        kind_col, level_col = st.columns(2)
        kind = kind_col.selectbox(
            "Negotiation type",
            kinds,
            index=kinds.index(scenario["kind"]),
            format_func=KIND_NAMES.get,
            disabled=locked,
            key=f"edit_kind_{sid}",
        )
        difficulty = level_col.selectbox(
            "Difficulty",
            levels,
            index=levels.index(scenario["difficulty"]),
            format_func=DIFFICULTY_LABELS.get,
            disabled=locked,
            key=f"edit_difficulty_{sid}",
        )
        kind_label = ""
        if not locked or scenario["kind"] == "OTHER":
            with st.expander(
                "Custom name for an Other type", expanded=scenario["kind"] == "OTHER"
            ):
                kind_label = st.text_input(
                    "Name for Other",
                    value=scenario.get("kind_label", ""),
                    help="Only used when Negotiation type is set to Other.",
                    max_chars=30,
                    key=f"edit_kind_label_{sid}",
                ).strip()
        kind_feedback = st.empty()
        items = item_rows(scenario, locked)
        with st.container(key="edit-actions"):
            submitted = st.form_submit_button(
                "Save changes", type="primary", width="stretch"
            )
    if not submitted:
        return

    changes: dict = {}
    for field, value in (
        ("title", title),
        ("counterpart", counterpart),
        ("context", context),
    ):
        if value != scenario[field]:
            changes[field] = value
    if kind == "OTHER":
        if not kind_label:
            kind_feedback.error("Enter a name under Custom name for an Other type.")
            return
        if kind_label != scenario.get("kind_label", ""):
            changes["kind_label"] = kind_label
    new_meeting = None if no_date else api.to_utc_iso(day, at, TZ)
    if new_meeting != meeting:
        changes["meeting_at"] = new_meeting
    if not locked:  # the backend would refuse these with 409 once tries exist
        if kind != scenario["kind"]:
            changes["kind"] = kind
        if difficulty != scenario["difficulty"]:
            changes["difficulty"] = difficulty
        keep = (
            "name",
            "unit",
            "direction",
            "start_value",
            "target_value",
            "walk_away_value",
        )
        before = [{k: i[k] for k in keep} for i in scenario["items"]]
        for row, old in zip(before, scenario["items"], strict=True):
            if old["unit"] == "CUSTOM":
                row["unit_label"] = old.get("unit_label", "")
        if items != before:
            changes["items"] = items
    if not changes:
        close_edit_dialog()
        st.rerun()
    hint = "Fix the fields above and press Save changes again."
    saved = write(api.update_scenario, sid, changes, hint=hint)
    if saved is not None:
        close_edit_dialog()
        open_screen(f"Saved “{saved['title']}”.", scenario=sid)


def refresh_arguments(notice: str) -> None:
    st.session_state["notice"] = notice
    st.rerun()


def new_argument_form(sid: int) -> None:
    with st.form(f"new_argument_{sid}"):
        text = st.text_area("Your argument", key=f"new_argument_text_{sid}")
        st.caption("This adds a quick reply. You choose when to send it in practice.")
        add, cancel = st.columns(2)
        if add.form_submit_button("Add argument", type="primary", width="stretch"):
            hint = "Edit your argument and try again."
            if write(api.create_argument, sid, text, "BACKUP", hint=hint) is not None:
                st.session_state.pop(f"adding_{sid}", None)
                refresh_arguments("Argument added to your practice replies.")
        if cancel.form_submit_button("Cancel", width="stretch"):
            st.session_state.pop(f"adding_{sid}", None)
            st.rerun()


def clear_argument_deletion() -> None:
    st.session_state.pop("argument_to_delete", None)


@st.dialog("Delete talking point?", on_dismiss=clear_argument_deletion)
def confirm_argument_deletion(argument: api.Argument) -> None:
    st.write("This permanently deletes the saved talking point. This cannot be undone.")
    st.markdown(plain(argument["text"]))
    cancel, remove = st.columns(2)
    if cancel.button("Cancel", key="cancel_delete_argument", width="stretch"):
        clear_argument_deletion()
        st.rerun()
    if remove.button(
        "Delete permanently",
        key="confirm_delete_argument",
        type="primary",
        width="stretch",
    ) and delete(api.delete_argument, argument["id"]):
        clear_argument_deletion()
        refresh_arguments("Argument deleted.")


def argument_row(argument: api.Argument) -> None:
    aid = argument["id"]
    with st.container(key=f"arg-{aid}"):
        text_col, menu_col = st.columns([3, 1.4], vertical_alignment="center")
        text_col.markdown(plain(argument["text"]))
        with menu_col.popover(
            "Edit argument", icon=":material/edit:", key=f"argument_menu_{aid}"
        ):
            if st.button(
                "Delete", icon=":material/delete:", key=f"delete_argument_{aid}"
            ):
                st.session_state["argument_to_delete"] = aid
            with st.form(f"edit_argument_{aid}", border=False):
                text = st.text_area(
                    "Your argument",
                    value=argument["text"],
                    key=f"edit_argument_text_{aid}",
                )
                if st.form_submit_button("Save", type="primary"):
                    hint = "Fix it and press Save again."
                    if text == argument["text"]:
                        st.info("Nothing to change yet.")
                    elif write(api.update_argument, aid, {"text": text}, hint=hint):
                        refresh_arguments("Argument saved.")
        if st.session_state.get("argument_to_delete") == aid:
            confirm_argument_deletion(argument)


def manage_arguments(
    sid: int, arguments: list[api.Argument], *, preparation: bool = False
) -> None:
    panel = st.expander(
        "Prepare your talking points" if preparation else "Manage saved arguments",
        icon=":material/edit_note:",
        type="compact",
        key=f"prepare_arguments_{sid}" if preparation else f"manage_arguments_{sid}",
        on_change="rerun",
    )
    if preparation and not panel.open:
        return
    with panel:
        if st.session_state.get(f"adding_{sid}"):
            new_argument_form(sid)
        else:
            st.button(
                "New argument",
                icon=":material/add:",
                key=f"add_argument_{sid}",
                type="primary",
                on_click=st.session_state.update,
                kwargs={f"adding_{sid}": True},
            )
            if not arguments:
                st.markdown(NO_ARGUMENTS)
        for argument in arguments:  # the backend's order: LEAD first
            argument_row(argument)


def numbers_card(scenario: api.Scenario) -> None:
    with st.container(border=True, key=f"box-numbers-{scenario['id']}"):
        st.subheader("Your numbers")
        st.caption(NUMBERS_CAPTION)
        with st.expander("What is a walk-away point?"):
            st.markdown(
                "It’s the least favourable offer you’d still accept. "
                "You can keep it private and use it to decide when to walk away."
            )
        for item in scenario["items"]:
            iid, unit = item["id"], unit_of(item)
            st.caption(plain(item["name"]))
            cols = st.columns(3)
            for col, label, field, key in (
                (cols[0], "Now", "start_value", f"num-now-{iid}"),
                (
                    cols[1],
                    "Your walk-away point",
                    "walk_away_value",
                    f"num-floor-{iid}",
                ),
                (cols[2], "Target", "target_value", f"numt-target-{iid}"),
            ):
                with col:
                    st.caption(label)
                    with st.container(key=key):
                        st.markdown(plain(fmt_value(item[field], unit)))
            st.html(  # ticks only: the numbers above it say it
                bar_html(
                    aria=numbers_aria(item),
                    start=item["start_value"],
                    end=item["target_value"],
                    floor=item["walk_away_value"],
                    gradient=True,
                )
            )


def other_side_card(scenario: api.Scenario) -> None:
    sid = scenario["id"]
    with st.container(border=True, key=f"box-other-{sid}"):
        with st.container(key=f"label-other-{sid}"):
            st.markdown("The other side")
        mono_col, name_col = st.columns([1, 4], vertical_alignment="center")
        with (
            mono_col,
            st.container(
                key=f"monogram-{sid}",
                horizontal=True,
                horizontal_alignment="center",
                vertical_alignment="center",
                width=46,
            ),
        ):
            st.markdown(plain(scenario["counterpart"][:1].upper()))
        with name_col:
            st.markdown(f"**{plain(first_upper(scenario['counterpart']))}**")
            if scenario["counterpart_role"]:
                st.caption(plain(scenario["counterpart_role"]))
        if scenario["counterpart_traits"]:
            with st.container(key=f"traits-{sid}", horizontal=True, gap="small"):
                for trait in scenario["counterpart_traits"]:
                    st.badge(plain(trait), color="gray")
        st.caption(AI_PLAYS_THEM)


def try_chip_label(attempt: api.Attempt, number: int, rows) -> str:
    if attempt["status"] == "ACTIVE":
        return f"Try {number} · in progress, round {on_round(attempt)}"
    if attempt["status"] == "NO_DEAL" or not rows or rows[0]["agreed"] is None:
        return f"Try {number} · no deal"
    first = rows[0]
    value = plain(fmt_value(first["agreed"], unit_of(first)))
    return f"Try {number} · {value} · {floor_words(first['above_floor'])}"


LEVEL_LINES = {
    "EASY": "Offers improve quickly, and your target can be within reach.",
    "MEDIUM": "Offers move in smaller steps and usually stop short of your target.",
    "HARD": "Offers improve more slowly and usually stop farther from your target.",
}
LEVEL_LOCKED = "Locked so your tries stay comparable."


def close_copy_dialog() -> None:
    for key in [k for k in st.session_state if str(k).startswith("copy_open_")]:
        st.session_state[key] = False


@st.dialog("Practise at another level", on_dismiss=close_copy_dialog)
def copy_dialog(scenario: api.Scenario) -> None:
    """The same negotiation at another level, as a new negotiation."""
    sid, level = scenario["id"], scenario["difficulty"]
    others = [code for code in DIFFICULTY_LABELS if code != level]
    picked = st.pills(
        "Level",
        others,
        format_func=DIFFICULTY_LABELS.get,
        key=f"copy_level_{sid}",
    )
    for code in others:
        st.caption(f"{DIFFICULTY_LABELS[code]}: {LEVEL_LINES[code]}")
    st.caption("A copy with the same numbers and arguments, and no tries yet.")
    if st.button("Make the copy", key=f"copy_submit_{sid}", type="primary"):
        if picked is None:
            st.info("Pick a level first.")
            return
        copy = write(api.copy_scenario, sid, picked)
        if copy is not None:
            close_copy_dialog()
            open_screen(f"Created “{copy['title']}”.", scenario=copy["id"])


def level_card(scenario: api.Scenario, summary: api.Summary) -> None:
    """The practice level: changeable until the first try; afterwards it is
    locked, and another level is a copy."""
    sid, level = scenario["id"], scenario["difficulty"]
    with st.container(border=True, key=f"level-{sid}"):
        st.markdown("**Practice level**")
        st.caption(
            "The level changes how quickly the other side improves its offer "
            "and how close it can get to your target."
        )
        if summary["tries"] > 0:
            st.markdown(f"{DIFFICULTY_LABELS[level]}: {LEVEL_LINES[level]}")
            st.caption(LEVEL_LOCKED)
            if st.button("Practise at another level", key=f"other_level_{sid}"):
                st.session_state[f"copy_open_{sid}"] = True
            if st.session_state.get(f"copy_open_{sid}"):
                copy_dialog(scenario)
            return
        picked = st.pills(
            "Practice level",
            list(DIFFICULTY_LABELS),
            default=level,
            required=True,
            format_func=DIFFICULTY_LABELS.get,
            label_visibility="collapsed",
            key=f"level_{sid}",
            on_change=lambda: st.session_state.update(level_changed=sid),
        )
        for col, (code, line) in zip(st.columns(3), LEVEL_LINES.items(), strict=True):
            col.caption(f"{DIFFICULTY_LABELS[code]}: {line}")
        # Only when the user picked one, so a stale read can never loop.
        changed = st.session_state.pop("level_changed", None) == sid
        if changed and picked and picked != level:
            saved = write(api.update_scenario, sid, {"difficulty": picked})
            if saved is not None:
                open_screen(f"Saved “{saved['title']}”.", scenario=sid)


def steps_card(summary: api.Summary) -> None:
    with st.container(border=True, key="room-steps"):
        st.subheader("Your preparation checklist")
        words = step_words(summary)
        first_open = next((n for n, (done, *_) in enumerate(words) if not done), None)
        for n, (col, (done, text, why)) in enumerate(
            zip(st.columns(4), words, strict=True)
        ):
            with col:
                if n == first_open:
                    st.badge("Now", color="violet")
                else:
                    st.caption(f"Step {n + 1}")
                show_step(n, done, text, why)
        ready = summary["ready_steps"]
        st.progress(ready / 4, text=f"{ready} of 4 ready")


def history_button(sid: int, key: str) -> None:
    if st.button("Practice history", icon=":material/history:", key=key):
        open_screen(scenario=sid, view="tries")


def tries_card(sid: int, attempts: list[api.Attempt]) -> None:
    numbers = try_numbers(attempts)
    with st.container(border=True, key=f"box-tries-{sid}"):
        st.subheader("Your tries")
        if not attempts:
            st.markdown(NO_TRIES)
        with st.container(horizontal=True):
            for attempt in sorted(attempts, key=lambda a: a["id"]):
                aid = attempt["id"]
                rows = None
                if attempt["status"] == "DEAL":  # only closed tries have an outcome
                    rows = load("Loading the room…", api.history_results, attempt)
                label = try_chip_label(attempt, numbers[aid], rows)
                if st.button(label, key=f"try_chip_{aid}"):
                    open_screen(attempt=aid)


def room_screen(sid: int) -> None:
    scenario = load("Loading the room…", api.get_scenario, sid)
    summary = all_summaries.get(sid) or load("Loading the room…", api.get_summary, sid)
    attempts = load("Loading the room…", api.attempt_history, sid)

    with st.container(key="label-room"):
        st.markdown("The negotiation room")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.title(plain(scenario["title"]))
        example_pill(scenario)
    st.caption(
        plain(
            f"Talk with {scenario['counterpart']} · "
            f"{fmt_meeting(scenario['meeting_at'])} · "
            f"{DIFFICULTY_LABELS[scenario['difficulty']]}"
        )
    )
    with st.container(horizontal=True, vertical_alignment="center"):
        if st.button("Edit", icon=":material/edit:", key=f"edit_{sid}"):
            st.session_state[f"edit_open_{sid}"] = True
        delete_negotiation_button(scenario, key=f"delete_scenario_{sid}")
    with st.container(key="room-practice", horizontal_alignment="center"):
        if st.button(
            "Start practice chat",
            width="stretch",
            icon=":material/arrow_forward:",
            key=f"start_{sid}",
            type="primary",
        ):
            start_try(sid)
        history_button(sid, f"all_tries_{sid}")
    if st.session_state.get(f"edit_open_{sid}"):
        edit_dialog(scenario, locked=summary["tries"] > 0)

    left, right = st.columns([3, 2], gap="medium")
    with left:
        numbers_card(scenario)
    with right:
        other_side_card(scenario)
    arguments = load("Loading talking points…", api.list_arguments, sid)
    manage_arguments(sid, arguments, preparation=True)
    steps_card(summary)
    level_card(scenario, summary)
    tries_card(sid, attempts)


# --- 4) Practice chat ---


def offers_by_item(attempt: api.Attempt) -> dict[int, list[api.Offer]]:
    by_item: dict[int, list[api.Offer]] = {}
    for rnd in attempt["rounds"]:
        for offer in rnd["counterpart_offer"]:
            by_item.setdefault(offer["item_id"], []).append(offer)
    return by_item


TRACK_LEGEND = "● their offer ┆ your floor ▏target"


def offer_bar(item: api.Item, values: list[float], height: int) -> str:
    """The track's bar for one item: ticks, earlier offers, the current dot."""
    unit = unit_of(item)
    aria = numbers_aria(item)
    if values:
        listed = ", ".join(aria_value(v, unit) for v in values)
        aria += f", offers {listed}, on the table {aria_value(values[-1], unit)}"
    return bar_html(
        aria=aria,
        start=item["start_value"],
        end=item["target_value"],
        floor=item["walk_away_value"],
        fill_to=values[-1] if values else None,
        past=values[:-1],
        current=values[-1] if values else None,
        height=height,
    )


def offer_improved(item: api.Item, current: float, previous: float) -> bool:
    return current > previous if item["direction"] == "MORE" else current < previous


def offer_status(item: api.Item, offer: api.Offer) -> tuple[str, str]:
    target = item["target_value"]
    value = offer["value"]
    reached = value >= target if item["direction"] == "MORE" else value <= target
    if reached:
        return "Target reached", "green"
    if offer["above_floor"]:
        return "Within your range", "violet"
    return "Outside your acceptable range", "orange"


def track_strip(attempt: api.Attempt, scenario: api.Scenario) -> None:
    """The compact track at the top: per item its offer and change, a thin bar
    with no text, one legend line, and the full card in an expander."""
    by_item = offers_by_item(attempt)
    items = scenario["items"]
    with st.container(border=True, key="track"):
        if attempt["rounds"]:
            st.markdown("**Their latest offer**")
            for column, item in zip(st.columns(len(items)), items, strict=True):
                offers = by_item.get(item["id"], [])
                if not offers:
                    continue
                values = [o["value"] for o in offers]
                unit = unit_of(item)
                line = f"{plain(item['name'])} **{plain(fmt_value(values[-1], unit))}**"
                movement = None
                if len(values) > 1:
                    change = values[-1] - values[-2]
                    if change:
                        improved = offer_improved(item, values[-1], values[-2])
                        movement = "Offer improved" if improved else "Offer got worse"
                        color = "green" if improved else "orange"
                        line += f" :{color}[({plain(fmt_change(change, unit))})]"
                    else:
                        line += " :gray[(no move)]"
                with column, st.container(key=f"offer-term-{item['id']}"):
                    st.markdown(line)
                    status, color = offer_status(item, offers[-1])
                    st.badge(status, color=color)
                    if movement:
                        st.caption(movement)
                    st.html(offer_bar(item, values, height=18))
        for item in items:
            unit = unit_of(item)
            current = fmt_value(item["start_value"], unit)
            target = fmt_value(item["target_value"], unit)
            st.caption(
                plain(
                    f"{item['name']} · Starting value {current} · Your target {target}"
                )
            )
        if attempt["rounds"]:
            st.caption(TRACK_LEGEND)
        with st.container(key="track-details"), st.expander("Show the track"):
            track_card(attempt, scenario)


def track_item(item: api.Item, offers: list[api.Offer]) -> tuple[bool, bool] | None:
    """One item of the full track; return (below the floor, moved) if offered."""
    unit = unit_of(item)
    name_col, offer_col = st.columns([1, 1.4])
    name_col.markdown(f"**{plain(item['name'])}**")
    values = [o["value"] for o in offers]
    result = None
    if offers:
        latest = offers[-1]
        change = values[-1] - values[-2] if len(values) > 1 else 0
        if change:
            color = (
                "green" if offer_improved(item, values[-1], values[-2]) else "orange"
            )
            move = f":{color}[{plain(fmt_change(change, unit))} this round]"
        else:
            move = ":gray[no move yet]"
        value = plain(fmt_value(latest["value"], unit))
        offer_col.markdown(f"On the table **{value}** {move}")
        result = (not latest["above_floor"], bool(change))
    st.html(offer_bar(item, values, height=32))
    legend(
        unit,
        start=item["start_value"],
        floor=item["walk_away_value"],
        target=item["target_value"],
        dot=("On the table", values[-1]) if values else None,
    )
    return result


def track_card(attempt: api.Attempt, scenario: api.Scenario) -> None:
    """The full track, inside "Show the track"."""
    by_item = offers_by_item(attempt)
    st.caption("How far their offer has moved toward your target")
    results = [
        r
        for item in scenario["items"]
        if (r := track_item(item, by_item.get(item["id"], []))) is not None
    ]
    if results:
        n = len(results)
        below = sum(1 for b, _ in results if b)
        moved = sum(1 for _, m in results if m)
        sentence = (
            "Every offer is above your floor."
            if below == 0
            else f"{below} of {n} offers are below your floor."
        )
        if len(attempt["rounds"]) > 1:
            sentence += (
                f" They moved on {moved} of {n} items this round."
                if moved
                else " They didn't move this round."
            )
        st.markdown(sentence)


def close_fork_dialog() -> None:
    st.session_state.pop("fork_round_id", None)
    for key in [k for k in st.session_state if str(k).startswith("fork_pick_open_")]:
        st.session_state[key] = False


def branch(attempt: api.Attempt, number: int, text: str, try_number: int) -> None:
    try:
        with st.spinner("Sending…"):
            new_try = api.fork_attempt(attempt["id"], number, text)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        hint = "Fix your answer and press Branch from here again."
        st.error(plain(f"{api.describe_422(error.detail)} {hint}"))
    except api.BackendError as error:
        st.error(plain(str(error)))
    else:
        close_fork_dialog()
        open_screen(
            f"New try branched from Try {try_number} at round {number}.",
            attempt=new_try["id"],
        )


@st.dialog("Try a different answer", on_dismiss=close_fork_dialog)
def fork_dialog(attempt: api.Attempt, rnd: api.Round, try_number: int) -> None:
    number = rnd["number"]
    label = f"Your new answer for round {number}"
    text = st.text_area(label, key=f"fork_text_{rnd['id']}")
    if st.button("Branch from here", key=f"fork_submit_{rnd['id']}", type="primary"):
        branch(attempt, number, text, try_number)


@st.dialog("Try a different answer", on_dismiss=close_fork_dialog)
def fork_pick_dialog(attempt: api.Attempt, try_number: int) -> None:
    aid = attempt["id"]
    rounds = [r["number"] for r in attempt["rounds"]]
    number = st.pills(
        "Which round?",
        rounds,
        default=rounds[-1],
        required=True,
        key=f"fork_round_{aid}",
    )
    number = number or rounds[-1]
    label = f"Your new answer for round {number}"
    text = st.text_area(label, key=f"fork_pick_text_{aid}")
    if st.button("Branch from here", key=f"fork_pick_submit_{aid}", type="primary"):
        branch(attempt, number, text, try_number)


def offer_chips(
    rnd: api.Round,
    items: dict,
    previous: dict[int, float],
    *,
    show_values: bool = False,
) -> None:
    """Small chips under their message: the change since their last offer."""
    moves = set()
    with st.container(horizontal=True):
        for offer in rnd["counterpart_offer"]:
            item = items.get(offer["item_id"])
            if item is None:
                continue
            before = previous.get(offer["item_id"])
            if before is None:
                value = fmt_value(offer["value"], unit_of(item))
                text = f"{item['name']} {value}"
                _, color = offer_status(item, offer)
            elif offer["value"] != before:
                change = fmt_change(offer["value"] - before, unit_of(item))
                text = f"{item['name']} {change}"
                improved = offer_improved(item, offer["value"], before)
                moves.add(improved)
                color = "green" if improved else "orange"
            else:
                text, color = f"{item['name']}, no move", "gray"
            if show_values and before is not None:
                value = fmt_value(offer["value"], unit_of(item))
                text = f"{item['name']} {value}"
                if offer["value"] != before:
                    text += f" ({change})"
            st.badge(plain(text), color=color)
            previous[offer["item_id"]] = offer["value"]

    if rnd["counterpart_offer"]:
        label, color = {
            frozenset(): (
                "Opening offer" if rnd["number"] == 1 else "Offer held",
                "gray",
            ),
            frozenset({True}): ("Offer improved", "green"),
            frozenset({False}): ("Offer got worse", "orange"),
            frozenset({True, False}): ("Mixed movement", "violet"),
        }[frozenset(moves)]
        st.badge(label, color=color)


def message_index(attempt: api.Attempt) -> None:
    if not attempt["rounds"]:
        return
    # A floating menu can end up off screen when navigation resets the scroll
    # position. Keep the links in the document so the browser can reach them.
    aid = attempt["id"]
    opened = st.session_state.get("message_index_for") == aid
    st.button(
        "Hide message index" if opened else "Find a message",
        icon=":material/search:",
        key=f"find_message_{aid}",
        on_click=st.session_state.update,
        args=({"message_index_for": None if opened else aid},),
    )
    if not opened:
        return
    with st.container(
        border=True, height=300 if len(attempt["rounds"]) > 3 else "content"
    ):
        for rnd in attempt["rounds"]:
            preview = " ".join(rnd["user_message"].split())
            if len(preview) > 85:
                preview = preview[:82].rstrip() + "…"
            st.html(f'<a href="#message-{rnd["id"]}">Go to round {rnd["number"]}</a>')
            st.caption(plain(preview))


def conversation(
    attempt: api.Attempt,
    scenario: api.Scenario,
    try_number: int,
    arriving_round: int | None = None,
    *,
    show_offer_values: bool = False,
) -> None:
    """Every round, oldest first. Under each of your messages you can branch."""
    items = {item["id"]: item for item in scenario["items"]}
    name = first_upper(scenario["counterpart"])
    them = api.counterpart_avatar(scenario["counterpart"])
    previous: dict[int, float] = {}
    message_index(attempt)
    for rnd in attempt["rounds"]:
        rid = rnd["id"]
        with st.container(key=f"round-{rid}"):
            st.html(f'<div id="message-{rid}" class="message-anchor"></div>')
            st.caption(f"Round {rnd['number']}")
        with st.chat_message("user", avatar=USER_AVATAR):
            with st.container(key=f"you-{rid}"):
                st.caption("You")
                st.markdown(plain(rnd["user_message"]))
            with st.container(
                key=f"branchrow-{rid}", horizontal=True, horizontal_alignment="right"
            ):
                if st.button(
                    "Try a different answer here", key=f"branch_{rid}", type="tertiary"
                ):
                    st.session_state["fork_round_id"] = rid
        with (
            st.chat_message("assistant", avatar=them),
            st.container(
                key=f"them-arriving-{rid}" if rid == arriving_round else f"them-{rid}"
            ),
        ):
            st.caption(f"**{plain(name)}**")
            reply = rnd["counterpart_message"]
            st.markdown(plain(reply) if reply else "No reply was saved for this round.")
            offer_chips(rnd, items, previous, show_values=show_offer_values)
            if rnd.get("reply_source") == "scripted":
                st.caption(SCRIPTED_REPLY)

    open_round = st.session_state.get("fork_round_id")
    for rnd in attempt["rounds"]:
        if rnd["id"] == open_round:
            fork_dialog(attempt, rnd, try_number)


def close_try(aid: int, outcome: str, notice: str) -> None:
    if write(api.close_attempt, aid, outcome) is not None:
        open_screen(notice, attempt=aid)


def send(aid: int, text: str) -> None:
    """Send one message. If it fails, the text is kept to show back."""
    unsent_key = f"unsent_{aid}"
    try:
        with st.spinner("Sending…"):
            reply = api.send_round(aid, text)
    except api.BackendError as error:
        st.session_state[unsent_key] = text
        st.error(plain(str(error)))
        if isinstance(error, api.BackendUnavailable):
            unsent_area(aid)  # nothing typed is lost, even when the backend is down
            st.stop()
        return
    st.session_state.pop(unsent_key, None)
    st.session_state["arriving_reply"] = (aid, reply["id"])
    st.rerun()  # the new round on screen is the confirmation


def unsent_area(aid: int) -> None:
    unsent_key = f"unsent_{aid}"
    if not st.session_state.get(unsent_key):
        return
    st.text_area("Your unsent message", key=unsent_key)
    if st.button("Send again", key=f"resend_{aid}"):
        send(aid, st.session_state[unsent_key])


def chat_header(attempt, scenario, try_number: int, live: bool) -> None:
    aid = attempt["id"]
    if st.button("← The room", key=f"back_{aid}", type="tertiary"):
        open_screen(scenario=scenario["id"])
    head, rounds = st.columns([3, 1], vertical_alignment="bottom")
    with head:
        st.title(plain(scenario["title"]))
        difficulty = DIFFICULTY_LABELS[scenario["difficulty"]]
        st.caption(
            plain(f"Try {try_number} · with {scenario['counterpart']} · {difficulty}")
        )
    if live:
        r = on_round(attempt)
        left = attempt["max_rounds"] - attempt["rounds_used"]
        clock = "round-clock-late" if left <= 3 else "round-clock"
        with rounds, st.container(key=clock):
            st.markdown(f"**Round {r}**")
            if r < 8:
                st.caption("End whenever you're ready")
            elif left > 0:
                st.caption(plural(left, "1 round left", f"{left} rounds left"))
            segments = '<span class="played"></span>' * attempt["rounds_used"]
            segments += "<span></span>" * left
            st.html(
                f'<div class="round-meter" role="img" '
                f'aria-label="{attempt["rounds_used"]} of {attempt["max_rounds"]} '
                f'rounds used">{segments}</div>'
            )


def on_the_table(attempt: api.Attempt) -> None:
    """One slim bar right above the input: done talking, walk away or accept."""
    aid = attempt["id"]
    latest = attempt["rounds"][-1]["counterpart_offer"] if attempt["rounds"] else []
    if any(not offer["above_floor"] for offer in latest):
        st.warning("Some terms fall short of your walk-away point.")
    with st.container(key="on-the-table", horizontal=True, vertical_alignment="center"):
        st.caption(
            "Decide on this offer" if latest else "Waiting for their first offer"
        )
        if st.button("Walk away", key=f"walk_{aid}"):
            close_try(aid, "NO_DEAL", "You walked away.")
        # Nothing to accept before their first offer.
        if latest and st.button(
            "Accept this offer", key=f"accept_{aid}", type="primary"
        ):
            close_try(aid, "DEAL", "You accepted the offer.")


def queue_message(key: str, messages) -> None:
    """A pill was chosen: queue its message and clear the pill, so a rerun with
    the same round count can never send it twice."""
    choice = st.session_state.get(key)
    if choice is not None:
        st.session_state["queued_message"] = messages[choice]
        st.session_state[key] = None


def requested_terms(scenario: api.Scenario) -> str:
    return ", ".join(
        f"{item['name']} of {fmt_value(item['target_value'], unit_of(item))}"
        for item in scenario["items"]
    )


def draft_suggestion(attempt: api.Attempt, scenario: api.Scenario) -> None:
    rounds = attempt["rounds"]
    terms = requested_terms(scenario)
    latest = rounds[-1]["counterpart_offer"] if rounds else []
    if not latest:
        heading = "Not sure how to start?"
        hint = "Say what you want. You can add one short reason."
        message = f"Could we agree on {terms}?"
    else:
        heading = "Not sure what to say next?"
        if any(not offer["above_floor"] for offer in latest):
            hint = "If the offer falls short of your limit, ask if they can improve it."
            message = f"Thanks for the offer. Could we get closer to {terms}?"
        else:
            hint = "Check the details before you agree."
            message = "Can we go over the terms once more before I decide?"

    with st.container(border=True, key="box-chat-help"):
        st.subheader(heading)
        st.markdown(hint)
        with st.container(key="quote-draft-suggestion"):
            st.markdown(plain(message))
        st.button(
            "Use this draft",
            icon=":material/edit_note:",
            key=f"use_draft_{attempt['id']}",
            on_click=st.session_state.update,
            kwargs={f"reply_{attempt['id']}": message},
        )
        st.caption("You can change the draft before you send it.")


def quick_replies(
    attempt: api.Attempt, scenario: api.Scenario, arguments: list[api.Argument]
) -> None:
    """Offer each unused suggestion in the current conversation."""
    aid, used = attempt["id"], attempt["rounds_used"]
    sent = {rnd["user_message"].strip().casefold() for rnd in attempt["rounds"]}
    texts = [a["text"] for a in arguments if a["text"].strip().casefold() not in sent]
    tactics = {
        "Ask for my target": f"Could we agree on {requested_terms(scenario)}?",
        **TACTICS,
    }
    tactics = {
        label: msg for label, msg in tactics.items() if msg.casefold() not in sent
    }

    with st.container(key="quick-replies"):
        if texts:
            key = f"argument_pick_{aid}_{used}"
            st.pills(
                "Send one of your arguments",
                list(range(len(texts))),
                format_func=lambda n: plain(texts[n]),
                key=key,
                on_change=queue_message,
                args=(key, texts),
            )
        if tactics:
            key = f"tactic_{aid}_{used}"
            st.pills(
                "Send a suggested reply" if used else "Send a suggested opening",
                list(tactics),
                key=key,
                on_change=queue_message,
                args=(key, tactics),
            )
        manage_arguments(scenario["id"], arguments)


def setup_tip(attempt: api.Attempt) -> None:
    """The coach's tip, on a try made by "Create and start practising"."""
    if attempt["rounds"] or not st.session_state.get(f"tip_{attempt['id']}"):
        return
    with (
        st.chat_message("assistant", avatar=api.COACH_AVATAR),
        st.container(key="setup-tip"),
    ):
        st.markdown(SETUP_TIP)


PRACTICE_ART = "/app/static/illustrations/practice-entry.webp"


def practice_intro(attempt: api.Attempt, scenario: api.Scenario) -> None:
    aid = attempt["id"]
    with st.container(border=True, key="box-practice-intro"):
        copy, art = st.columns([1, 1], gap="large", vertical_alignment="center")
        with copy:
            st.caption(plain(scenario["title"]))
            st.title("Before you start")
            st.markdown(PRACTICE_NOTE)
            st.caption(PRACTICE_REPLAY_EXAMPLE)
            if st.button(
                "Enter practice chat",
                icon=":material/arrow_forward:",
                key=f"enter_practice_{aid}",
                type="primary",
                width="stretch",
            ):
                st.session_state["practice_entered"] = aid
                st.session_state["practice_reveal"] = aid
                st.rerun()
            if st.button("Back to the room", key=f"intro_back_{aid}", type="tertiary"):
                open_screen(scenario=scenario["id"])
        with art:
            st.html(f'<img class="practice-art" src="{PRACTICE_ART}" alt="">')


def chat_screen(attempt, scenario, arguments, try_number: int) -> None:
    """Chat first: the messages fill the page, the input is pinned below."""
    aid = attempt["id"]
    if st.session_state.pop("practice_reveal", None) == aid:
        st.html('<div class="practice-transition" aria-hidden="true"></div>')
    chat_header(attempt, scenario, try_number, live=True)
    if not attempt["rounds"]:
        st.info(
            "Send your first message below to start the negotiation.",
            icon=":material/forum:",
        )
        draft_suggestion(attempt, scenario)
    track_strip(attempt, scenario)
    setup_tip(attempt)
    arriving = st.session_state.pop("arriving_reply", None)
    round_id = arriving[1] if arriving and arriving[0] == aid else None
    conversation(attempt, scenario, try_number, arriving_round=round_id)

    full = attempt["rounds_used"] >= attempt["max_rounds"]
    if full:
        st.info(TEN_ROUNDS)
    else:
        if attempt["rounds"]:
            with st.expander(
                "Help writing your next reply", icon=":material/edit_note:"
            ):
                draft_suggestion(attempt, scenario)
        quick_replies(attempt, scenario, arguments)
    on_the_table(attempt)
    if full:
        unsent_area(aid)
        return

    # st.chat_input is pinned to the bottom of the page, wherever it is called.
    placeholder = f"Your reply to {scenario['counterpart']}…"
    typed = st.chat_input(placeholder, key=f"reply_{aid}")
    message = st.session_state.pop("queued_message", None) or typed
    if message:
        send(aid, message)
    unsent_area(aid)


# --- 5) Outcome, the read-only conversation, and the tries tree ---


def outcome_sentence(rows: list[api.OutcomeRow], status: str) -> str:
    """Built only from the backend's above_floor and verdicts."""
    if status == "NO_DEAL":
        return "You walked away, so nothing was agreed."
    above = sum(1 for r in rows if r["above_floor"])
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICT_ICONS}
    parts = [f"{above} of {len(rows)} items closed above your floor."]
    if counts["REACHED_TARGET"]:
        parts.append(f"You reached your target on {counts['REACHED_TARGET']}.")
    if counts["MAXED_OUT"]:
        parts.append(f"You got all they could give on {counts['MAXED_OUT']}.")
    if counts["LEFT_ON_TABLE"]:
        parts.append(f"They had room left on {counts['LEFT_ON_TABLE']}.")
    return " ".join(parts)


def further(a: float, b: float, direction: str) -> float:
    """Whichever of two values lies further toward the user's side."""
    return max(a, b) if direction == "MORE" else min(a, b)


def revealed_card(rows, parent_rows, parent_number) -> None:
    """parent_rows is given only for a fork whose parent is closed."""
    parent = {r["item_id"]: r["agreed"] for r in parent_rows or []}
    with st.container(border=True, key="revealed"):
        with st.container(key="label-revealed"):
            st.markdown("Revealed: where their line was")
        st.caption(
            "Their line is the best deal the other side could offer in this practice."
        )
        for row in rows:
            unit = unit_of(row)
            start, target = row["start_value"], row["target_value"]
            limit, agreed = row["hidden_limit"], row["agreed"]
            hollow = parent.get(row["item_id"])  # the parent try's value
            aria = (
                f"Now {aria_value(start, unit)}, your floor "
                f"{aria_value(row['walk_away_value'], unit)}, target "
                f"{aria_value(target, unit)}, their line {aria_value(limit, unit)}"
            )
            if agreed is not None:
                aria += f", you closed at {aria_value(agreed, unit)}"
            if hollow is not None:
                aria += f", Try {parent_number} at {aria_value(hollow, unit)}"
            st.markdown(f"**{plain(row['name'])}**")
            st.html(
                bar_html(
                    aria=aria,
                    start=start,
                    end=further(target, limit, row["direction"]),
                    floor=row["walk_away_value"],
                    room=(agreed if agreed is not None else start, limit),
                    line=limit,
                    current=agreed,
                    parent=hollow,
                    target=target,
                )
            )
            legend(
                unit,
                start=start,
                floor=row["walk_away_value"],
                target=target,
                line=limit,
                parent=None if hollow is None else (parent_number, hollow),
                dot=None if agreed is None else ("You closed at", agreed),
            )
        reachable = sum(1 for r in rows if r["target_was_reachable"])
        st.markdown(
            f"Their line was at or past your target on {reachable} of "
            f"{len(rows)} items."
        )


def outcome_table(rows: list[api.OutcomeRow]) -> None:
    if not rows:
        return
    with st.container(border=True, key="box-table"):
        st.subheader("Terms at a glance")
        for index, row in enumerate(rows):
            if index:
                st.divider()
            unit = unit_of(row)
            agreed = (
                "No agreement"
                if row["agreed"] is None
                else fmt_value(row["agreed"], unit)
            )
            st.markdown(f"**{plain(row['name'])}**")
            with st.container(horizontal=True, key=f"result-terms-{index}"):
                for label, value in (
                    ("Your target", fmt_value(row["target_value"], unit)),
                    ("Agreed", agreed),
                    ("Their best possible offer", fmt_value(row["hidden_limit"], unit)),
                ):
                    with st.container(width="content"):
                        st.caption(label)
                        st.markdown(plain(value))
            st.markdown(verdict_words(row))


TACTIC_WORDS = {
    "ANCHOR": "Named a number",
    "JUSTIFY": "Gave a reason",
    "QUESTION": "Asked a question",
    "TRADE": "Offered a trade",
    "CONCEDE": "Moved toward them",
    "ALTERNATIVE": "Mentioned another option",
    "ACCEPT": "Accepted",
    "OTHER": "Other",
}


def ask_for_feedback(aid: int) -> None:
    """POST feedback; on success the card shows it after the rerun."""
    try:
        with st.spinner("Writing your feedback…"):
            api.request_feedback(aid)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        st.error(plain(str(error)))
        return
    st.rerun()  # the review in the card is the confirmation


def feedback_card(attempt: api.Attempt) -> None:
    aid = attempt["id"]
    with st.container(border=True, key=f"feedback-{aid}"):
        st.subheader("Coach feedback")
        if attempt["rounds_used"] == 0:
            st.markdown("There are no rounds to review.")
            return
        feedback = load("Loading the outcome…", api.get_feedback, aid)
        if feedback is None:
            st.caption("Get a round-by-round review of this try.")
            if st.button("Get feedback", key=f"feedback_get_{aid}", type="primary"):
                ask_for_feedback(aid)
            return
        for note in feedback["rounds"]:
            words = TACTIC_WORDS.get(note["tactic"], "Other")
            st.markdown(f"**Round {note['number']} · {words}**")
            st.markdown(plain(note["note"]))
        st.markdown("**What worked**")
        st.markdown("\n".join(f"- {plain(line)}" for line in feedback["strengths"]))
        if feedback["missed"]:
            st.markdown("**What you could try**")
            st.markdown("\n".join(f"- {plain(line)}" for line in feedback["missed"]))
        st.markdown("**Next time**")
        st.markdown(plain(feedback["next_try"]))
        if st.button("Write it again", key=f"feedback_redo_{aid}", type="tertiary"):
            ask_for_feedback(aid)


def tree_order(attempts: list[api.Attempt]) -> list[tuple[api.Attempt, int]]:
    """Tries with no parent by id, each followed depth-first by its forks."""
    by_id = {a["id"]: a for a in attempts}
    children: dict[int | None, list[api.Attempt]] = {}
    for a in sorted(attempts, key=lambda a: a["id"]):
        parent = a["parent_attempt_id"] if a["parent_attempt_id"] in by_id else None
        children.setdefault(parent, []).append(a)
    ordered: list[tuple[api.Attempt, int]] = []

    def visit(parent: int | None, depth: int) -> None:
        for a in children.get(parent, []):
            ordered.append((a, depth))
            visit(a["id"], depth + 1)

    visit(None, 0)
    return ordered


def round_message(attempt: api.Attempt, number: int | None) -> str | None:
    for r in attempt["rounds"]:
        if r["number"] == number:
            return r["user_message"]
    return None


def try_title(attempt: api.Attempt, n: int, here: bool) -> str:
    if attempt["status"] == "ACTIVE":
        title = f"**Try {n}** · In progress · round {on_round(attempt)}"
    else:
        status = "Deal" if attempt["status"] == "DEAL" else "No deal"
        used = attempt["rounds_used"]
        rounds = plural(used, "1 round", f"{used} rounds")
        title = f"**Try {n} · {status} · {rounds}**"
    return title + (" · you're here" if here else "")


def try_card(attempt, numbers, by_id, outcomes, here: int | None) -> None:
    aid = attempt["id"]
    with st.container(border=True, key=f"try-{aid}"):
        head, button = st.columns([4.4, 1.3], vertical_alignment="center")
        with head:
            st.markdown(try_title(attempt, numbers[aid], aid == here))
            st.caption(f"Started {fmt_meeting(attempt['created_at'])}")
            parent = by_id.get(attempt["parent_attempt_id"])
            if parent is not None:
                at_round = attempt["forked_at_round"]
                st.caption(f"from Try {numbers[parent['id']]}, round {at_round}")
                mine = round_message(attempt, at_round)
                if mine is not None and mine != round_message(parent, at_round):
                    st.caption("You tried instead:")
                    with st.container(key=f"quote-{aid}"):
                        st.markdown(plain(mine))
            for row in outcomes.get(aid, []):
                unit = unit_of(row)
                agreed = (
                    "—" if row["agreed"] is None else fmt_value(row["agreed"], unit)
                )
                st.markdown(
                    f"{plain(row['name'])} {plain(agreed)} · {verdict_words(row)}"
                )
        active = attempt["status"] == "ACTIVE"
        label = "Continue" if active else "View summary"
        if button.button(label, key=f"open_attempt_{aid}"):
            open_screen(attempt=aid)
        if button.button("Read conversation", key=f"read_attempt_{aid}"):
            open_screen(attempt=aid, view="chat")


def tries_tree(attempts: list[api.Attempt], here: int | None) -> None:
    numbers = try_numbers(attempts)
    by_id = {a["id"]: a for a in attempts}
    outcomes = {
        a["id"]: load("Loading the outcome…", api.history_results, a)
        for a in attempts
        if a["status"] != "ACTIVE"  # only closed tries have an outcome
    }
    st.subheader("Your tries")
    if not attempts:
        st.markdown(NO_TRIES)
    for attempt, depth in tree_order(attempts):
        if depth:
            indent = min(depth, 4)
            line, card = st.columns([indent, 20 - indent])
            with line, st.container(key=f"connector-{attempt['id']}"):
                st.space("small")
            with card:
                try_card(attempt, numbers, by_id, outcomes, here)
        else:
            try_card(attempt, numbers, by_id, outcomes, here)


def clear_attempt_deletion() -> None:
    st.session_state.pop("attempt_to_delete", None)


@st.dialog("Delete this try?", on_dismiss=clear_attempt_deletion)
def confirm_attempt_deletion(aid: int, sid: int, try_number: int) -> None:
    st.write(
        f"This permanently deletes Try {try_number}, including its conversation "
        "and outcome. This cannot be undone."
    )
    cancel, remove = st.columns(2)
    if cancel.button("Cancel", key="cancel_delete_attempt", width="stretch"):
        clear_attempt_deletion()
        st.rerun()
    if remove.button(
        "Delete permanently",
        key="confirm_delete_attempt",
        type="primary",
        width="stretch",
    ) and delete(api.delete_attempt, aid):
        clear_attempt_deletion()
        open_screen(f"Deleted Try {try_number}.", scenario=sid)


def outcome_screen(attempt, scenario, siblings, try_number: int) -> None:
    aid = attempt["id"]
    rows = load("Loading the outcome…", api.get_outcome, aid)
    numbers = try_numbers(siblings)
    parent = {a["id"]: a for a in siblings}.get(attempt["parent_attempt_id"])
    parent_rows = None
    if parent is not None and parent["status"] != "ACTIVE":
        parent_rows = load("Loading the outcome…", api.get_outcome, parent["id"])

    with st.container(horizontal=True):
        if st.button(
            "Back to the conversation",
            icon=":material/arrow_back:",
            key=f"back_chat_{aid}",
            type="tertiary",
        ):
            open_screen(attempt=aid, view="chat")
        history_button(scenario["id"], f"summary_history_{aid}")
        if st.button(
            "Delete this try",
            icon=":material/delete:",
            key=f"delete_attempt_{aid}",
            type="tertiary",
        ):
            st.session_state["attempt_to_delete"] = aid
    used = attempt["rounds_used"]
    rounds = plural(used, "1 round", f"{used} rounds")
    status = "Deal" if attempt["status"] == "DEAL" else "No deal"
    with st.container(key="label-outcome"):
        st.markdown(f"Try {try_number} · {status} after {rounds}")
    first = rows[0] if rows else None
    if attempt["status"] == "DEAL" and first and first["agreed"] is not None:
        st.title(plain(f"You closed at {fmt_value(first['agreed'], unit_of(first))}."))
    else:
        st.title("No deal this time.")
    st.markdown(outcome_sentence(rows, attempt["status"]))

    with st.container(border=True, key="box-reflection"):
        st.subheader("What to take into your next conversation")
        if attempt["status"] == "NO_DEAL":
            st.markdown(
                "Ending a conversation is an option when the terms don’t work for you."
            )
        elif rows and all(row["above_floor"] for row in rows):
            st.markdown("Every agreed term met the boundary you set before practising.")
        elif any(row["above_floor"] is False for row in rows):
            st.markdown("Review which agreed terms fell short of your boundaries.")
        if attempt["rounds"]:
            st.caption(
                "Review the moment the first offer appeared. What question could "
                "you ask to learn which terms are flexible?"
            )
        else:
            st.caption(
                "Next time, try opening with one clear request and a reason for it."
            )

    parent_number = numbers.get(parent["id"]) if parent else None
    revealed_card(rows, parent_rows, parent_number)
    outcome_table(rows)
    feedback_card(attempt)

    again_col, branch_col, _ = st.columns([1.3, 1.7, 2])
    if again_col.button(
        "Practise again", key=f"again_{aid}", type="primary", width="stretch"
    ):
        start_try(scenario["id"])
    if attempt["rounds"] and branch_col.button(
        "Try a different answer", key=f"branch_pick_{aid}", width="stretch"
    ):
        st.session_state[f"fork_pick_open_{aid}"] = True
    if attempt["rounds"] and st.session_state.get(f"fork_pick_open_{aid}"):
        fork_pick_dialog(attempt, try_number)

    st.divider()
    tries_tree(siblings, here=aid)
    if st.session_state.get("attempt_to_delete") == aid:
        confirm_attempt_deletion(aid, scenario["id"], try_number)


def read_only_chat(attempt, scenario, try_number: int) -> None:
    aid = attempt["id"]
    chat_header(attempt, scenario, try_number, live=False)
    active = attempt["status"] == "ACTIVE"
    with st.container(horizontal=True):
        label = "Continue practice" if active else "View summary"
        if st.button(label, key=f"to_outcome_{aid}", type="primary"):
            open_screen(attempt=aid)
        history_button(scenario["id"], f"chat_history_{aid}")
    with st.container(border=True, key=f"box-attempt-summary-{aid}"):
        st.subheader("Attempt summary")
        used = attempt["rounds_used"]
        rounds = plural(used, "1 round", f"{used} rounds")
        if active:
            st.markdown(f"In progress · {rounds} saved")
        else:
            rows = load("Loading the outcome…", api.get_outcome, aid)
            status = "Deal" if attempt["status"] == "DEAL" else "No deal"
            st.markdown(f"{status} · {rounds}")
            st.markdown(outcome_sentence(rows, attempt["status"]))
    if attempt["rounds"]:
        track_strip(attempt, scenario)
    st.subheader("Conversation history")
    if not attempt["rounds"]:
        st.info("There are no saved messages for this attempt yet.")
        return
    conversation(attempt, scenario, try_number, show_offer_values=True)


def attempt_screen(aid: int, view: str | None) -> None:
    spinner = "Loading the conversation…"
    attempt = load(spinner, api.get_attempt, aid)
    sid = attempt["scenario_id"]
    scenario = load(spinner, api.get_scenario, sid)
    history = (
        api.attempt_history if attempt["status"] != "ACTIVE" else api.list_attempts
    )
    siblings = load(spinner, history, sid)
    numbers = try_numbers(siblings)
    try_number = numbers.get(aid, len(numbers) + 1)
    note_screen("practice" if attempt["status"] == "ACTIVE" else "outcome")
    if view == "chat":
        read_only_chat(attempt, scenario, try_number)
        return
    if attempt["status"] == "ACTIVE":
        if st.session_state.get("practice_entered") != aid:
            practice_intro(attempt, scenario)
            return
        arguments = load(spinner, api.list_arguments, sid)
        chat_screen(attempt, scenario, arguments, try_number)
    else:
        st.session_state.pop("practice_entered", None)
        outcome_screen(attempt, scenario, siblings, try_number)


def tries_screen(sid: int) -> None:
    scenario = load("Loading the room…", api.get_scenario, sid)
    attempts = load("Loading the room…", api.attempt_history, sid)
    if st.button("← The room", key=f"back_room_{sid}", type="tertiary"):
        open_screen(scenario=sid)
    st.title(plain(scenario["title"]))
    st.header("Practice history")
    st.caption("Review each attempt’s saved conversation and result.")
    tries_tree(attempts, here=None)


# --- the page ---

st.set_page_config(
    page_title=BRAND_NAME,
    page_icon="app/static/branding/favicon.svg",
    layout="wide",
)
if appearance_theme() == "dark":
    dark_css = CSS
    for light, dark in DARK_COLORS.items():
        dark_css = dark_css.replace(light, dark)
    st.html(dark_css + DARK_WIDGETS)
else:
    st.html(CSS)
with st.container(key="mobile-brand"):
    brand_logo(compact=True)
if api.DEMO_MODE:
    st.caption(
        ":material/lock: Shared demo · Use fictional details. "
        "Everyone with access sees the same workspace."
    )
TZ = st.context.timezone  # the viewer's time zone; None means UTC


def query_id(name: str) -> int | None:
    value = st.query_params.get(name)
    return int(value) if value and value.isdigit() else None


# One anonymous id per browser session, sent with every backend call.
if "analytics_id" not in st.session_state:
    st.session_state["analytics_id"] = api.new_analytics_id()
api.set_analytics_id(st.session_state["analytics_id"])


def note_screen(name: str) -> None:
    """Count a screen once per visit: a rerun on the same screen sends nothing."""
    if st.session_state.get("last_screen") != name:
        st.session_state["last_screen"] = name
        api.track_screen(name)


scenario_id = query_id("scenario")
attempt_id = query_id("attempt")
if attempt_id is None:
    st.session_state.pop("practice_entered", None)
view = st.query_params.get("view")
is_new = st.query_params.get("new") == "1"

try:
    with st.spinner("Loading your negotiations…"):
        api.health()
except api.BackendError as error:
    backend_down(error)

all_scenarios, all_summaries = load("Loading your negotiations…", api.overview_data)
if is_new:
    screen = "new"
elif attempt_id is not None:
    screen = "attempt"
elif scenario_id is not None:
    screen = "room"
else:
    screen = "overview"
profile = load("Loading your negotiations…", api.get_profile)
USER_AVATAR = PROFILE_AVATARS[selected_avatar(profile)][1]
if is_new and "setup" in st.session_state:
    # Keep the set-up before the sidebar reads the draft, so both agree.
    prepare_setup(st.session_state["setup"])
    keep_draft(st.session_state["setup"])
saved_draft = load("Loading your negotiations…", api.get_draft)
if not is_setup(saved_draft):
    saved_draft = None  # not a set-up the page can continue
sidebar(
    all_scenarios,
    all_summaries,
    screen,
    scenario_id,
    profile,
    saved_draft,
)

if notice := st.session_state.pop("notice", None):
    st.success(plain(notice))
if alert := st.session_state.pop("alert", None):
    st.error(plain(alert))

if attempt_id is not None:
    attempt_screen(attempt_id, view)
elif scenario_id is not None and view == "tries":
    note_screen("room")
    tries_screen(scenario_id)
elif scenario_id is not None:
    note_screen("room")
    room_screen(scenario_id)
elif is_new:
    note_screen("setup")
    setup_screen(saved_draft)
else:
    note_screen("overview")
    overview(all_scenarios, all_summaries, saved_draft, profile)


if st.session_state.pop("scroll_to_top", False):
    # Reset the main scroller only after an in-app navigation has rendered.
    st.html(
        "<script>requestAnimationFrame(() => "
        'document.getElementById("stMain")?.scrollTo({top: 0, behavior: "instant"}));'
        "</script>",
        unsafe_allow_javascript=True,
    )

if pending := st.session_state.get("negotiation_to_delete"):
    confirm_negotiation_deletion(*pending)
