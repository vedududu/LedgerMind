"""How the website looks: the glass style (CSS), and the live map of the office that lights up while the desks work."""

from pathlib import Path
from urllib.parse import quote

LOGO = str(Path(__file__).with_name("logo.png"))  # the star with the name
MARK = str(Path(__file__).with_name("mark.png"))  # the star alone: the browser tab, and the AI's picture in the chat

STYLE = """
<style>
:root { --teal:#2FE0C8; --blue:#4C8DFF; --amber:#FFB36B; --ink:#EEF3FC; --muted:#9AA8C0; --line:rgba(255,255,255,.13);
        --glass:linear-gradient(140deg, rgba(255,255,255,.10), rgba(255,255,255,.035));
        --shine:inset 0 1px 0 rgba(255,255,255,.16), 0 18px 44px rgba(0,0,0,.35); }

/* the night sky behind the glass */
.stApp { background:
    radial-gradient(46vw 56vh at 34% 48%, rgba(58,104,255,.34), rgba(58,104,255,.13) 42%, transparent 100%),
    radial-gradient(36vw 52vh at 72% 56%, rgba(255,140,60,.26), rgba(255,140,60,.09) 42%, transparent 100%),
    radial-gradient(70vw 50vh at 50% -8%, rgba(72,122,255,.30), rgba(72,122,255,.10) 45%, transparent 100%),
    radial-gradient(48vw 60vh at -6% 96%, rgba(32,198,182,.22), rgba(32,198,182,.07) 45%, transparent 100%), #050813; }
[data-testid="stHeader"], [data-testid="stBottomBlockContainer"] { background:transparent; }
[data-testid="stBottom"] > div { background:linear-gradient(rgba(5,8,19,0), rgba(5,8,19,.94) 38%); }  /* the talk fades out under the question box */
[data-testid="stHeader"] { backdrop-filter:blur(14px); -webkit-backdrop-filter:blur(14px); }
.block-container { padding-top:6rem; }
h1 { font-weight:300 !important; letter-spacing:-.02em; }
h2, h3 { font-weight:400 !important; letter-spacing:-.01em; }

/* the three pages, as glass pills on top */
[data-testid="stTopNavLink"] { border:1px solid var(--line); border-radius:999px; background:var(--glass); padding:.3rem 1rem; }
[data-testid="stTopNavLink"][aria-current="page"] { border-color:rgba(47,224,200,.55); background:rgba(47,224,200,.13); }

/* everything that is a sheet of glass */
[data-testid="stForm"], [data-testid="stMetric"], [data-testid="stExpander"] details, .flow,
[data-testid="stChatInput"] > div, div[data-testid="stButton"] button {
    background:var(--glass); border:1px solid var(--line); border-radius:22px; box-shadow:var(--shine);
    backdrop-filter:blur(22px) saturate(150%); -webkit-backdrop-filter:blur(22px) saturate(150%); }
[data-testid="stForm"] { padding:1.4rem 1.5rem; }
[data-testid="stMetric"] { padding:1rem 1.2rem; }
[data-testid="stChatInput"] > div { border-radius:999px; padding:.25rem .5rem .25rem 1rem; }
[data-testid="stChatInput"] { background:transparent; border:0; }
[data-testid="stChatInput"] > div:focus-within { border-color:rgba(47,224,200,.6); box-shadow:0 0 34px rgba(47,224,200,.18); }
[data-testid="stBaseButton-primaryFormSubmit"] { border-radius:999px; background:linear-gradient(100deg, var(--teal), var(--blue)); border:0; }
[data-testid="stBaseButton-primaryFormSubmit"] * { color:#04121A; font-weight:600; }
[data-testid="stBaseButton-secondaryFormSubmit"] { border-radius:999px; background:transparent; }
[data-testid="stAlertContainer"] { border-radius:18px; border:1px solid var(--line); box-shadow:var(--shine);
    backdrop-filter:blur(22px); -webkit-backdrop-filter:blur(22px); }
[data-testid="stVegaLiteChart"] { border:1px solid var(--line); border-radius:22px; overflow:hidden; }

/* the welcome */
.hello { text-align:center; color:var(--muted); font-size:.95rem; margin-top:3vh; }
.st-key-welcome h1 { text-align:center; font-size:clamp(2rem, 5vw, 3.1rem); line-height:1.15; padding:.2rem 0 .4rem; }
.st-key-welcome [data-testid="stCaptionContainer"] { text-align:center; margin-bottom:1.6rem; }
.st-key-welcome div[data-testid="stButton"] button { min-height:150px; padding:1.1rem 1.2rem; align-items:flex-start;
    justify-content:flex-start; text-align:left; transition:transform .18s, border-color .18s, box-shadow .18s; }
.st-key-welcome div[data-testid="stButton"] button > div { width:100%; justify-content:flex-start; }
.st-key-welcome div[data-testid="stButton"] button > div, .st-key-welcome div[data-testid="stButton"] button span { align-items:flex-start; }
.st-key-welcome div[data-testid="stButton"] button:hover { transform:translateY(-3px); border-color:rgba(47,224,200,.6);
    box-shadow:0 0 34px rgba(47,224,200,.16); color:var(--ink); }
.st-key-welcome div[data-testid="stButton"] button p { font-size:.92rem; line-height:1.45; white-space:normal; }
.st-key-welcome div[data-testid="stButton"] button strong { display:block; font-size:1.02rem; font-weight:500; margin-bottom:.35rem; color:var(--teal); }

/* the chat */
[data-testid="stChatMessage"] { background:transparent; padding:.4rem 0; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { width:fit-content; max-width:82%; margin-left:auto;
    padding:.75rem 1.15rem; border-radius:22px 22px 6px 22px; border:1px solid rgba(255,179,107,.35);
    background:linear-gradient(120deg, rgba(255,160,84,.26), rgba(255,160,84,.08)); box-shadow:var(--shine); }
[data-testid="stChatMessageAvatarUser"] { display:none; }

/* the popup: something waits for your yes */
.st-key-popup { position:fixed; right:28px; bottom:118px; z-index:999; width:auto !important; animation:pop-up .45s cubic-bezier(.2,1.5,.4,1) both; }
.st-key-popup a { padding:.75rem 1.25rem .75rem .9rem; border-radius:999px; border:1px solid rgba(255,179,107,.75);
    background:linear-gradient(120deg, rgba(110,62,24,.88), rgba(60,36,24,.88)); backdrop-filter:blur(20px); -webkit-backdrop-filter:blur(20px);
    animation:ring 1.9s ease-out infinite; }
.st-key-popup a:hover { background:linear-gradient(120deg, rgba(150,86,34,.95), rgba(90,52,30,.95)); }
.st-key-popup a p, .st-key-popup a span { color:#FFE3C7; }
.st-key-popup a [data-testid="stIconMaterial"] { color:var(--amber); font-size:1.35rem; animation:bell 1.9s ease-in-out infinite; transform-origin:50% 10%; }
@keyframes pop-up { from { transform:translateY(40px) scale(.7); opacity:0; } }
@keyframes ring { from { box-shadow:0 0 0 0 rgba(255,179,107,.55), 0 12px 34px rgba(0,0,0,.45); }
                  to { box-shadow:0 0 0 18px rgba(255,179,107,0), 0 12px 34px rgba(0,0,0,.45); } }
@keyframes bell { 0%, 30%, 100% { transform:rotate(0); } 6%, 18% { transform:rotate(15deg); } 12%, 24% { transform:rotate(-15deg); } }

/* the live map of the office: it stays on top while the talk scrolls under it */
[data-testid="stLayoutWrapper"]:has(> .st-key-map) { position:sticky; top:3.8rem; z-index:50; }
.st-key-map .flow { background:linear-gradient(140deg, rgba(40,52,92,.62), rgba(20,26,48,.62)); }
.flow { display:grid; grid-template-columns:minmax(0,1fr) 46px minmax(0,1.15fr) 46px minmax(0,1fr); align-items:center;
        padding:1rem 1.1rem; margin-bottom:.9rem; }
.flow svg { width:100%; height:100%; display:block; overflow:visible; }
.flow path { fill:none; stroke:rgba(255,255,255,.14); stroke-width:1.5; vector-effect:non-scaling-stroke; transition:stroke .4s; }
.flow path.done { stroke:var(--teal); }
.flow path.working { stroke:var(--teal); stroke-dasharray:5 6; animation:run .7s linear infinite; }
.flow path.waiting { stroke:var(--amber); }
@keyframes run { to { stroke-dashoffset:-11; } }
.desks { display:grid; gap:.55rem; }
.desk { display:flex; align-items:center; gap:.65rem; min-width:0; padding:.55rem .7rem; border-radius:15px;
        border:1px solid rgba(255,255,255,.10); background:rgba(255,255,255,.04); transition:all .4s; }
.desk i { width:9px; height:9px; flex:none; border-radius:50%; background:rgba(255,255,255,.22); }
.desk b { display:block; font-weight:500; font-size:.84rem; color:var(--ink); line-height:1.25; }
.desk small { display:block; font-size:.71rem; color:var(--muted); line-height:1.3; }
.desk.working { border-color:var(--teal); background:rgba(47,224,200,.12); box-shadow:0 0 26px rgba(47,224,200,.28); }
.desk.working i { background:var(--teal); animation:breathe 1s ease-in-out infinite; }
.desk.done { border-color:rgba(47,224,200,.42); } .desk.done i { background:var(--teal); box-shadow:0 0 10px var(--teal); }
.desk.waiting { border-color:var(--amber); background:rgba(255,179,107,.12); box-shadow:0 0 26px rgba(255,179,107,.22); }
.desk.waiting i { background:var(--amber); animation:breathe 1.6s ease-in-out infinite; }
.desk.failed { border-color:rgba(255,120,110,.6); } .desk.failed i { background:#FF786E; }
.desk.skipped { opacity:.36; }
@keyframes breathe { 50% { transform:scale(1.7); opacity:.55; } }

/* the two side panels for recruiters, in the empty space left and right of the page's column */
.side { --gap:calc((100vw - 736px) / 2); --w:clamp(210px, calc(var(--gap) - 40px), 300px); position:fixed; z-index:990; width:var(--w); }
.side.left { left:calc((var(--gap) - var(--w)) / 2); top:84px; max-height:calc(100vh - 104px); overflow-y:auto; scrollbar-width:none; }
.side.right { right:calc((var(--gap) - var(--w)) / 2); top:84px; display:flex; flex-direction:column; gap:14px; }
.side .sheet { padding:1rem 1.1rem; border-radius:22px; border:1px solid var(--line); background:var(--glass); box-shadow:var(--shine);
               backdrop-filter:blur(22px) saturate(150%); -webkit-backdrop-filter:blur(22px) saturate(150%); }
.side.left .sheet + .sheet { margin-top:14px; }
.side .label { font-size:.66rem; letter-spacing:.2em; text-transform:uppercase; color:var(--muted); margin-bottom:.65rem; }
.side .label::after { content:""; display:block; width:34px; height:2px; margin-top:.45rem; background:linear-gradient(90deg, var(--teal), var(--blue)); }
.side .what { font-size:1.02rem; font-weight:500; line-height:1.3; color:var(--ink); margin-bottom:.35rem; }
.side .what span { color:var(--teal); }
.side .plain { font-size:.76rem; line-height:1.45; color:#B9C4D8; }
.side ol { list-style:none; margin:0; padding:0; counter-reset:step; }
.side li { counter-increment:step; position:relative; padding:0 0 .6rem 1.9rem; font-size:.8rem; color:var(--ink); line-height:1.3; }
.side li::before { content:counter(step); position:absolute; left:0; top:0; width:1.25rem; height:1.25rem; border-radius:50%;
                   display:grid; place-items:center; font-size:.66rem; font-weight:600; color:#04121A; background:linear-gradient(135deg, var(--teal), var(--blue)); }
.side li:last-child { padding-bottom:0; }
.side li small { display:block; font-size:.69rem; color:var(--muted); margin-top:.1rem; }
.side .scores { display:grid; grid-template-columns:1fr 1fr; gap:.5rem; }
.side .scores div { padding:.55rem .65rem; border-radius:14px; border:1px solid rgba(255,255,255,.09); background:rgba(255,255,255,.035); }
.side .scores b { display:block; font-size:1.15rem; font-weight:500; color:var(--teal); line-height:1.1; }
.side .scores small { font-size:.66rem; color:var(--muted); line-height:1.25; display:block; margin-top:.15rem; }
.side .chips { display:flex; flex-wrap:wrap; gap:.35rem; margin-top:.2rem; }
.side .chips span { font-size:.66rem; padding:.2rem .55rem; border-radius:999px; border:1px solid var(--line); color:#C9D3E6; }
.side .link { display:inline-block; margin-top:.75rem; font-size:.76rem; color:var(--teal) !important; text-decoration:none !important; }
.side .link:hover { text-shadow:0 0 12px rgba(47,224,200,.6); }
.side .safe li::before { content:"✓"; }
.side .right-safe { display:block; }
@media (max-height:940px) { .side .right-safe { display:none; } }  /* short screens: the bell needs that room */
@media (max-width:1199px) { .side.left, .side.right { display:none; } }
@media (min-width:1200px) { .st-key-popup { bottom:24px; } }  /* wide screens: the bell sits in the corner, below the right panel  */

/* the card for recruiters: "would you like to ask Vedant out... for an interview?" */
/* --gap = the empty strip right of the page's column (704px + padding); the card sizes itself to fit it */
.hire { container-type:inline-size; padding:1.15rem 1.2rem 1.05rem; border-radius:24px; border:1px solid rgba(47,224,200,.35);
        background:linear-gradient(150deg, rgba(40,58,104,.55), rgba(16,22,42,.62)); box-shadow:var(--shine), 0 0 40px rgba(47,224,200,.10);
        backdrop-filter:blur(22px) saturate(150%); -webkit-backdrop-filter:blur(22px) saturate(150%); }
.hire .heart { width:46px; height:46px; display:block; margin:0 0 .6rem; transform-origin:center;
               filter:drop-shadow(0 0 7px rgba(47,224,200,.85)) drop-shadow(0 0 18px rgba(76,141,255,.45)); animation:heartbeat 1.25s ease-in-out infinite; }
.hire .heart path { fill:url(#heart-colour); transition:fill .25s; }
@keyframes heartbeat { 0%,100% { transform:scale(1); } 14% { transform:scale(1.22); } 28% { transform:scale(1); }
                       42% { transform:scale(1.14); } 70% { transform:scale(1); } }
.hire .q1 { font-size:.76rem; color:var(--muted); }
.hire .q2 { font-weight:500; font-size:1.34rem; line-height:1.18; color:var(--ink); margin:.15rem 0 .5rem; }
.hire .q2 span { color:var(--teal); text-shadow:0 0 16px rgba(47,224,200,.5); }
.hire .small { font-size:.78rem; color:#B9C4D8; line-height:1.45; margin-bottom:.9rem; }
.hire .btns { display:flex; gap:.5rem; }
.hire .btns > * { flex:1; cursor:pointer; text-align:center; text-decoration:none !important; border-radius:999px; padding:.52rem .4rem;
                  font-size:.78rem; font-weight:600; transition:all .2s; }
.hire .yes { background:linear-gradient(100deg, var(--teal), var(--blue)); color:#04121A !important; box-shadow:0 0 16px rgba(47,224,200,.35); }
.hire .yes:hover { box-shadow:0 0 26px rgba(47,224,200,.7); transform:translateY(-1px); }
.hire .no { border:1px solid var(--line); color:var(--muted) !important; }
.hire .no .b { display:none; }
.hire .no:hover { border-color:rgba(255,120,110,.55); color:#FF786E !important; }
.hire .no:hover .a { display:none; } .hire .no:hover .b { display:inline; }
.hire:has(.yes:hover) .heart { animation-duration:.55s; }                         /* excited */
.hire:has(.no:hover) .heart { animation:none; transform:scale(.9); filter:none; }  /* heartbroken */
.hire:has(.no:hover) .heart path { fill:#3A4256; }
@container (max-width:236px) { .hire .heart { width:36px; height:36px; } .hire .q2 { font-size:1.12rem; }
                               .hire .btns { flex-direction:column; gap:.4rem; } }
/* not enough room on the right: no fixed card. Instead it pops up once, 3 s after the first answer */
.hire-close, .hire-pop { display:none; }
.hire-pop { position:fixed; inset:0; z-index:1000005; opacity:0; visibility:hidden; animation:hire-pop-in .45s ease 3s forwards; }
@keyframes hire-pop-in { to { opacity:1; visibility:visible; } }
.hire-backdrop { position:absolute; inset:0; background:rgba(3,5,12,.66); backdrop-filter:blur(4px); cursor:pointer; }
.hire.pop { position:absolute; top:50%; left:50%; right:auto; width:min(320px, calc(100vw - 40px)); transform:translate(-50%, -50%); }
.hire .x { position:absolute; top:.55rem; right:.9rem; color:var(--muted); font-size:1.1rem; cursor:pointer; }
.hire .x:hover { color:var(--ink); }
@media (max-width:1199px) { .hire-pop { display:block; } }
.hire-close:checked + .hire-pop { display:none !important; }
[data-testid="stElementContainer"]:has(.hire), [data-testid="stElementContainer"]:has(.side) { position:absolute; }  /* the card takes no room in the page */

@media (max-width:640px) {
    .flow { grid-template-columns:minmax(0,1fr) 14px minmax(0,1.1fr) 14px minmax(0,1fr); padding:.7rem .6rem; }
    .desk { padding:.45rem .5rem; gap:.4rem; } .desk b { font-size:.7rem; } .desk small { font-size:.62rem; }
    .desk i, [data-testid="stChatMessageAvatarCustom"], [data-testid="stChatMessage"] > img { display:none; }
    .st-key-popup { right:16px; bottom:122px; }
    .st-key-welcome div[data-testid="stButton"] button { min-height:0; } }
@media (prefers-reduced-motion:reduce) { .flow *, .flow, .st-key-popup, .st-key-popup *, .hire .heart { animation:none !important; }
    .hire-pop { animation-duration:.01s; } }
</style>
"""

DESKS = {  # its name in the graph: (its name on the page, what it does)
    "sql_desk": ("Records desk", "looks in the database"),
    "docs_desk": ("Policies desk", "reads the bank's rules"),
    "actions_desk": ("Actions desk", "prepares, never does"),
}
WIRES = {"sql_desk": 16.7, "docs_desk": 50, "actions_desk": 83.3}  # how high each desk's wire ends (0 = top, 100 = bottom)


def desk_box(state, name, words):
    return f'<div class="desk {state}"><i></i><div><b>{name}</b><small>{words}</small></div></div>'


def office_map(steps, ending=None):
    """The office as a picture: supervisor -> desks -> answer.

    steps:  what every desk is doing, for example {"sql_desk": ("working", 0.0), "supervisor": ("done", 1.2)}
    ending: None while the office works, then "done", "failed", "waiting" (for a person) or "decided" (by a person)
    """
    def state_of(desk):
        state = steps.get(desk, ("skipped" if ending else "", 0))[0]
        return "failed" if ending and state == "working" else state  # it started, but never finished

    def words_for(desk, idle_words):
        state, seconds = steps.get(desk, ("", 0))
        return f"done in {seconds:.1f} s" if state == "done" else idle_words

    def wires(direction):
        lines = []
        for desk, height in WIRES.items():
            state = state_of(desk)
            if direction == "out" and state == "done":  # the desk is ready: its slip travels to the answer
                state = {None: "working", "waiting": "waiting"}.get(ending, "done")
            elif direction == "out":
                state = ""
            start, end = (50, height) if direction == "in" else (height, 50)
            lines.append(f'<path class="{state}" d="M0 {start} C50 {start} 50 {end} 100 {end}"/>')
        return f'<svg viewBox="0 0 100 100" preserveAspectRatio="none">{"".join(lines)}</svg>'

    desks = "".join(desk_box(state_of(desk), name, words_for(desk, words)) for desk, (name, words) in DESKS.items())
    last = {
        "done": ("done", "Answer", "ready"),
        "failed": ("failed", "Answer", "not this time"),
        "waiting": ("waiting", "You", "must say yes first"),
        "decided": ("done", "You", "decided"),
        None: (state_of("combine"), "Answer", "puts it together"),
    }[ending]
    return (f'<div class="flow">{desk_box(state_of("supervisor"), "Supervisor", words_for("supervisor", "picks the right desk"))}'
            f'{wires("in")}<div class="desks">{desks}</div>{wires("out")}{desk_box(*last)}</div>')


# The card for recruiters (pure HTML and CSS: Streamlit Cloud does not run a page's own scripts)
CONTACT_EMAIL = "vedant3715@gmail.com"
INTERVIEW_MAILTO = (f"mailto:{CONTACT_EMAIL}?subject=" + quote("Interview invite (via LedgerMind) 💙")
                    + "&body=" + quote("Hi Vedant,\n\nI tried LedgerMind and would like to talk about a role at our company.\n\n"))
HIRE_CARD = (
    '<svg class="heart" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="heart-colour" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#2FE0C8"/><stop offset="1" stop-color="#4C8DFF"/></linearGradient></defs>'
    '<path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 '
    '19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>'
    '<div class="q1">Would you like to ask Vedant out…</div>'
    '<div class="q2">…for an <span>interview?</span></div>'
    '<div class="small">Builds AI that asks a human before it touches anyone&#39;s money. Emotionally available, technically too.</div>'
    f'<div class="btns"><a class="yes" href="{INTERVIEW_MAILTO}" target="_blank">Yes! 💙</a>'
    '<span class="no"><span class="a">Maybe later</span><span class="b">Sure? 🥺</span></span></div>')
GITHUB = "https://github.com/vedududu/LedgerMind"
LEFT_PANEL = f"""<div class="side left">
<div class="sheet"><div class="label">The project</div>
<div class="what">A multi-agent AI office for a <span>pretend bank</span></div>
<div class="plain">Staff ask in plain English. AI desks look up records and rules, and prepare actions that a person must approve.</div></div>
<div class="sheet"><div class="label">How it works</div><ol>
<li>Supervisor<small>LangGraph router · gpt-oss-120b on Groq</small></li>
<li>Records desk<small>text-to-SQL · read-only · SQL guardrails</small></li>
<li>Policies desk<small>hybrid search: meaning + keywords + reranker</small></li>
<li>Actions desk<small>tool calling → the bank's rules check it</small></li>
<li>You approve<small>LangGraph pause · every decision logged</small></li></ol></div>
<div class="sheet"><div class="label">Sealed exams · run once</div><div class="scores">
<div><b>60/60</b><small>SQL agent</small></div><div><b>43/44</b><small>policy answers</small></div>
<div><b>39/40</b><small>picks the right desk</small></div><div><b>20/20</b><small>"do it" vs "may I?"</small></div>
<div><b>23/24</b><small>whole system</small></div><div><b>0/10</b><small>tricks got past approval</small></div></div></div>
</div>"""
BUILT_SHEET = f"""<div class="sheet"><div class="label">Built with</div><div class="chips">
<span>LangGraph</span><span>Groq</span><span>SQLite</span><span>ChromaDB</span><span>BM25</span><span>Streamlit</span>
<span>FastAPI</span><span>MCP</span><span>Docker</span><span>GitHub Actions</span><span>625 tests</span></div>
<a class="link" href="{GITHUB}" target="_blank">Source code on GitHub ↗</a></div>"""
SAFE_SHEET = """<div class="sheet right-safe"><div class="label">Safe by design</div><ol class="safe">
<li>The database is read-only</li><li>The AI only proposes</li><li>The bank's rules check every proposal</li>
<li>A person says yes: here, you</li><li>Every visitor gets their own practice bank</li></ol></div>"""
HIRE_FLOAT = f'<div class="side right"><div class="hire float">{HIRE_CARD}</div>{SAFE_SHEET}{BUILT_SHEET}</div>'
# For small screens: shown once, 3 s after it is drawn. The hidden checkbox remembers "closed"; ✕, "Maybe later" and
# a tap outside the card all tick it.
HIRE_POPUP = ('<input type="checkbox" id="hire-close" class="hire-close"><div class="hire-pop">'
              '<label for="hire-close" class="hire-backdrop"></label><div class="hire pop"><label for="hire-close" class="x" title="Close">✕</label>'
              + HIRE_CARD.replace('<span class="no">', '<label for="hire-close" class="no">').replace('</span></span></div>', '</span></label></div>')
              + '</div></div>')
