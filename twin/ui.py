"""Responsive Gradio interface for the Digital Twin."""

import gradio as gr


EXAMPLES = [
    "Tell me about your background and experience.",
    "What kinds of projects are you working on now?",
    "What are your strongest technical skills?",
    "How can I get in touch with you?",
]
EXAMPLE_LABELS = ["Career story", "Current projects", "Technical strengths", "Get in touch"]

SPARK = """<svg aria-hidden="true" viewBox="0 0 24 24" fill="none">
  <path d="M12 2.5c0 5.2 4.3 9.5 9.5 9.5-5.2 0-9.5 4.3-9.5 9.5
           0-5.2-4.3-9.5-9.5-9.5 5.2 0 9.5-4.3 9.5-9.5Z"
        fill="currentColor"/>
</svg>"""

HEADER = """
<header class="twin-brandbar">
  <div class="twin-brand"><span class="twin-monogram" aria-hidden="true">AR</span>
    <span>Arunendu Roy</span>
  </div>
  <div class="twin-brand-actions">
    <span class="twin-edition"><span aria-hidden="true"></span> Digital twin</span>
    <a class="twin-profile-link" href="https://www.linkedin.com/in/arunenduroy/"
       target="_blank" rel="noopener noreferrer" aria-label="Arunendu Roy on LinkedIn"
       title="Arunendu Roy on LinkedIn">
      <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor">
        <path d="M20.45 2H3.55C2.69 2 2 2.68 2 3.52v16.96c0 .84.69 1.52 1.55 1.52h16.9c.85 0
          1.55-.68 1.55-1.52V3.52c0-.84-.7-1.52-1.55-1.52ZM8 19H5V9.5h3V19ZM6.5 8.2a1.73
          1.73 0 1 1 0-3.46 1.73 1.73 0 0 1 0 3.46ZM19 19h-3v-4.62c0-1.1-.02-2.52-1.53-2.52
          -1.53 0-1.77 1.2-1.77 2.44V19h-3V9.5h2.88v1.3h.04c.4-.76 1.38-1.56 2.84-1.56
          3.04 0 3.54 2 3.54 4.6V19Z"/>
      </svg>
    </a>
    <a class="twin-profile-link" href="https://github.com/royarun957"
       target="_blank" rel="noopener noreferrer" aria-label="Arunendu Roy on GitHub"
       title="Arunendu Roy on GitHub">
      <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor">
        <path d="M12 .75a11.25 11.25 0 0 0-3.56 21.92c.56.1.77-.24.77-.54l-.02-2.1
          c-3.13.68-3.8-1.33-3.8-1.33-.51-1.3-1.25-1.65-1.25-1.65-1.03-.7.07-.69.07-.69
          1.13.08 1.73 1.16 1.73 1.16 1.01 1.72 2.65 1.22 3.3.93.1-.73.39-1.22.71-1.5
          -2.5-.29-5.13-1.25-5.13-5.56 0-1.23.44-2.23 1.16-3.02-.12-.29-.5-1.43.11-2.98
          0 0 .95-.3 3.1 1.15a10.8 10.8 0 0 1 5.63 0c2.15-1.46 3.1-1.15 3.1-1.15.61 1.55.23
          2.69.11 2.98.72.79 1.16 1.79 1.16 3.02 0 4.32-2.64 5.27-5.15 5.55.4.35.76 1.04.76
          2.09l-.01 3.1c0 .3.2.65.78.54A11.25 11.25 0 0 0 12 .75Z"/>
      </svg>
    </a>
  </div>
</header>
"""

INTRO = """
<section class="twin-intro" aria-labelledby="twin-heading">
  <p class="twin-eyebrow"><span aria-hidden="true"></span> THE INTERACTIVE PROFILE</p>
  <h1 id="twin-heading">Get to know <em>Arunendu.</em></h1>
  <p class="twin-lede">Explore my work in reliability engineering, incident response, and applied AI.
    Ask about my career, my projects, or how to get in touch.</p>
  <div class="twin-art" aria-hidden="true">
    <svg viewBox="0 0 430 206" preserveAspectRatio="xMidYMid slice">
      <defs>
        <pattern id="twin-grid" width="22" height="22" patternUnits="userSpaceOnUse">
          <path d="M22 0H0V22" fill="none" stroke="#fff" stroke-opacity=".13"/>
        </pattern>
        <radialGradient id="twin-halo">
          <stop stop-color="#d5cdff" stop-opacity=".85"/>
          <stop offset="1" stop-color="#7763f1" stop-opacity="0"/>
        </radialGradient>
        <linearGradient id="twin-core" x1="0" x2="1" y1="0" y2="1">
          <stop stop-color="#fff"/>
          <stop offset="1" stop-color="#b9aaff"/>
        </linearGradient>
      </defs>
      <path d="M0 0h430v206H0z" fill="url(#twin-grid)"/>
      <circle cx="264" cy="107" r="115" fill="url(#twin-halo)"/>
      <g transform="translate(264 107)" fill="none" stroke="#f4efff">
        <circle r="47" opacity=".52"/>
        <circle r="68" opacity=".33"/>
        <circle r="91" opacity=".3" stroke-dasharray="2 6"/>
        <ellipse rx="131" ry="38" transform="rotate(-24)" opacity=".7"/>
        <ellipse rx="124" ry="37" transform="rotate(29)" opacity=".45"/>
        <circle cx="-108" cy="51" r="3" fill="#ece7ff"/>
        <circle cx="106" cy="-46" r="4" fill="#ece7ff"/>
        <circle cx="73" cy="69" r="3" fill="#ece7ff"/>
        <path d="M0-32C0-14 14 0 32 0 14 0 0 14 0 32 0 14-14 0-32 0-14 0 0-14 0-32Z"
              fill="url(#twin-core)" stroke="none"/>
      </g>
    </svg>
    <span class="twin-art-index">01 / PROFILE</span>
    <span class="twin-art-caption">HUMAN EXPERIENCE<br>AI INTERFACE</span>
  </div>
</section>
"""

CHAT_HEADER = f"""
<header class="twin-chat-head">
  <span class="twin-avatar">{SPARK}</span>
  <div class="twin-chat-label"><h2>Arunendu’s Twin</h2><p>AI profile assistant</p></div>
  <span class="twin-live"><span aria-hidden="true"></span> AI CHAT</span>
</header>
"""

WELCOME = f"""
<div class="twin-welcome">
  <span class="twin-welcome-icon">{SPARK}</span>
  <h3>What would you like to know?</h3>
  <p>Pick a starting point or ask something in your own words.</p>
</div>
"""

CHAT_NOTE = """<p class="twin-note">AI-generated replies can be incomplete. Verify important details.</p>"""


def build_ui(chat) -> gr.Blocks:
    with gr.Blocks(title="Arunendu Roy · Digital Twin", fill_width=True) as demo:
        gr.HTML(HEADER, elem_id="twin-header")
        with gr.Row(elem_id="twin-layout"):
            gr.HTML(INTRO, elem_id="twin-profile")
            with gr.Column(elem_id="twin-chat"):
                gr.HTML(CHAT_HEADER, elem_id="twin-chat-header")
                gr.ChatInterface(
                    chat,
                    chatbot=gr.Chatbot(
                        label="Conversation",
                        show_label=False,
                        elem_id="twin-messages",
                        placeholder=WELCOME,
                        height="clamp(370px, 52dvh, 550px)",
                        layout="bubble",
                    ),
                    textbox=gr.Textbox(
                        label="Your message",
                        placeholder="Ask about Arunendu’s work…",
                        elem_id="twin-message",
                        lines=1,
                        max_lines=5,
                        submit_btn="Send",
                    ),
                    examples=EXAMPLES,
                    example_labels=EXAMPLE_LABELS,
                    cache_examples=False,
                    fill_height=False,
                )
                gr.HTML(CHAT_NOTE, elem_id="twin-chat-note")
    return demo


THEME = gr.themes.Base(primary_hue="violet", neutral_hue="slate", font=["system-ui", "sans-serif"]).set(
    body_background_fill="#f5f4fa",
    body_background_fill_dark="#141320",
    body_text_color="#1d1930",
    body_text_color_dark="#f3efff",
    button_primary_background_fill="#5b3fc7",
    button_primary_background_fill_dark="#a897ff",
    button_primary_text_color="#ffffff",
    button_primary_text_color_dark="#20173c",
)


CSS = """
.gradio-container:has(#twin-layout) {
  --card: #fff;
  --text: #1d1930;
  --muted: #605a74;
  --line: #e6e2ef;
  --accent: #583bbb;
  --tint: #f0ebff;
  --surface: #faf8fe;
  --shadow: 0 24px 70px -32px #3224504d, 0 1px 3px #2016360d;
  --green: #2a946c;
  width: 100% !important;
  max-width: 1220px !important;
  margin: 0 auto !important;
  padding: 0 clamp(16px, 4vw, 52px) 36px !important;
  background: transparent !important;
  color: var(--text);
}
.dark .gradio-container:has(#twin-layout),
.gradio-container.dark:has(#twin-layout) {
  --card: #1e1b2e;
  --text: #f3efff;
  --muted: #b7aecb;
  --line: #373149;
  --accent: #c0b1ff;
  --tint: #31264d;
  --surface: #242036;
  --shadow: 0 24px 70px -30px #03020aaa;
  --green: #6de0ae;
}
.gradio-container:has(#twin-layout) .main {
  max-width: 100%;
  padding: 0;
}

#twin-header, #twin-profile, #twin-chat-header, #twin-chat-note {
  background: transparent;
  color: var(--text);
  border: 0;
  overflow: visible;
  padding: 0;
}
#twin-header .html-container, #twin-profile .html-container,
#twin-chat-header .html-container, #twin-chat-note .html-container {
  padding: 0;
}
.twin-brandbar {
  padding: 20px 0;
  border-bottom: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}
.twin-brand { display: flex; align-items: center; gap: 11px; font-size: 15px; font-weight: 720; }
.twin-brand-actions { display: flex; align-items: center; gap: 9px; }
.twin-brandbar .twin-profile-link {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--card);
  color: var(--accent);
}
.twin-brandbar .twin-profile-link svg { width: 20px; height: 20px; color: var(--accent); }
.twin-brandbar .twin-profile-link:hover { background: var(--tint); border-color: var(--accent); }
.twin-brandbar .twin-profile-link:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.twin-monogram {
  display: grid;
  place-items: center;
  width: 36px;
  aspect-ratio: 1;
  border-radius: 12px;
  background: var(--text);
  color: var(--card);
  font-size: 12px;
  letter-spacing: -.03em;
}
.twin-edition, .twin-live {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  white-space: nowrap;
  border-radius: 99px;
  border: 1px solid var(--line);
  padding: 6px 11px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 660;
}
.twin-edition > span, .twin-live > span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--green);
}
#twin-layout {
  display: grid;
  grid-template-columns: minmax(0, .8fr) minmax(0, 1.32fr);
  gap: clamp(24px, 4vw, 56px);
  align-items: start;
  margin-top: clamp(14px, 3.2vw, 36px);
}
#twin-layout > * { min-width: 0 !important; }
.twin-intro { padding-top: clamp(16px, 3vw, 40px); }
.twin-eyebrow {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 0 0 18px !important;
  font: 650 11px/1.3 ui-monospace, monospace;
  letter-spacing: .12em;
  color: var(--accent);
}
.twin-eyebrow span { width: 19px; height: 1px; background: currentColor; }
.twin-intro h1 {
  margin: 0;
  color: var(--text);
  font-size: clamp(40px, 5.3vw, 70px);
  font-weight: 735;
  line-height: .96;
  letter-spacing: -.065em;
  overflow-wrap: normal;
}
.twin-intro h1 em {
  display: block;
  color: var(--accent);
  font-style: normal;
}
.twin-lede {
  max-width: 35ch;
  margin: 22px 0 28px !important;
  color: var(--muted);
  font-size: clamp(15px, 1.6vw, 17px);
  line-height: 1.66;
}
.twin-art {
  position: relative;
  isolation: isolate;
  aspect-ratio: 2.08;
  overflow: hidden;
  border-radius: 24px;
  background: radial-gradient(ellipse at 75% 72%, #6454d9, transparent 64%), #34236a;
  color: #f7f3ff;
}
.twin-art svg { position: absolute; inset: 0; width: 100%; height: 100%; }
.twin-art-index, .twin-art-caption {
  position: absolute;
  left: 17px;
  color: #f7f3ff !important;
  font: 500 10px/1.5 ui-monospace, monospace;
  letter-spacing: .08em;
}
.twin-art-index { top: 15px; opacity: .8; }
.twin-art-caption { bottom: 15px; }

#twin-chat {
  gap: 0;
  min-width: 0 !important;
  border-radius: 26px;
  border: 1px solid var(--line);
  background: var(--card);
  box-shadow: var(--shadow);
  overflow: hidden;
  color: var(--text);
}
.twin-chat-head {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 17px 20px;
  border-bottom: 1px solid var(--line);
}
.twin-avatar, .twin-welcome-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 40px;
  aspect-ratio: 1;
  border-radius: 13px;
  color: var(--accent);
  background: var(--tint);
}
.twin-avatar svg, .twin-welcome-icon svg { width: 21px; height: 21px; color: var(--accent); }
.twin-chat-label { flex: 1; }
.twin-chat-label h2 { margin: 0; font-size: 15px; font-weight: 730; color: var(--text); }
.twin-chat-label p { margin: 2px 0 0 !important; font-size: 12px; color: var(--muted); }
.twin-live { font: 650 10px/1.3 ui-monospace, monospace; letter-spacing: .06em; }

#twin-messages {
  border: 0;
  border-radius: 0;
  background: var(--card);
  color: var(--text);
}
#twin-messages .bubble-wrap {
  background: var(--card);
  scrollbar-color: var(--line) transparent;
}
.twin-welcome { text-align: center; padding: 0 14px; }
.twin-welcome-icon { width: 48px; margin: 0 auto 13px; border-radius: 16px; }
.twin-welcome h3 {
  color: var(--text);
  font-size: clamp(19px, 2.4vw, 25px);
  font-weight: 710;
  line-height: 1.22;
  letter-spacing: -.045em;
  margin: 0 0 6px;
}
.twin-welcome p { color: var(--muted); font-size: 13px; margin: 0 !important; }
#twin-messages .examples {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  max-width: 410px;
  width: 100%;
}
#twin-messages button.example {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  min-width: 0;
  min-height: 43px;
  height: auto;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: var(--surface);
  color: var(--text);
  text-align: left;
}
#twin-messages button.example .example-text { color: inherit; font-size: 12px; }
#twin-messages button.example::after { content: "↗"; color: var(--accent); font-size: 15px; }
#twin-messages button.example:hover {
  border-color: var(--accent);
  background: var(--tint);
}
#twin-messages .message { border-radius: 16px; }
#twin-messages .user-row .message, #twin-messages .message.user {
  background: var(--tint);
  color: var(--text);
  border-color: var(--line);
}
#twin-messages .bot-row .message, #twin-messages .message.bot {
  background: var(--surface);
  color: var(--text);
  border-color: var(--line);
}
#twin-chat .gr-group:has(.gr-group #twin-message) {
  width: auto;
  margin: 0 16px;
  border: 1px solid var(--line);
  border-radius: 15px;
  box-shadow: none;
  background: var(--surface);
}
#twin-chat .gr-group:has(.gr-group #twin-message):focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--tint);
}
#twin-message { border: 0; background: transparent; padding: 5px 7px; }
#twin-message textarea {
  background: transparent;
  color: var(--text);
  border: 0;
  box-shadow: none;
  font-size: 16px;
  min-height: 42px;
}
#twin-message textarea::placeholder { color: var(--muted); opacity: 1; }
#twin-message button { border-radius: 10px; min-height: 40px; }
#twin-message .submit-button:not(:disabled) {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--card);
  font-weight: 700;
}
#twin-message .submit-button:not(:disabled):hover { filter: brightness(1.13); }
#twin-chat :is(button, a):focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.twin-note {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.4;
  margin: 9px 16px 13px !important;
  text-align: center;
}

@media (max-width: 720px) {
  #twin-layout { grid-template-columns: minmax(0, 1fr); gap: 22px; }
  .twin-intro { padding-top: 6px; }
  .twin-eyebrow { margin-bottom: 10px !important; }
  .twin-intro h1 { font-size: clamp(39px, 8vw, 58px); }
  .twin-intro h1 em { display: inline; }
  .twin-lede { max-width: 58ch; margin: 10px 0 0 !important; }
  .twin-art { display: none; }
}
@media (max-width: 460px) {
  .twin-brandbar { padding: 13px 0; }
  .twin-brandbar .twin-edition { display: none; }
  #twin-chat { border-radius: 20px; }
  .twin-chat-head { padding: 13px; }
  #twin-chat .gr-group:has(.gr-group #twin-message) { margin: 0 10px; }
  #twin-messages { height: clamp(330px, 48dvh, 415px) !important; }
}
"""
