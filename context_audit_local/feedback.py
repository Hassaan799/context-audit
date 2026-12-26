"""Offline developer feedback. No report or session data enters the draft."""

from . import __version__


DIALOG = """
<dialog id="feedback" aria-labelledby="feedback-title" aria-describedby="privacy-note">
  <div class="heading">
    <h2 id="feedback-title">Developer feedback</h2>
    <button id="dismiss" aria-label="Close feedback">×</button>
  </div>
  <p id="privacy-note">Only your choices and the app version appear in the draft.
    Nothing is sent or saved by Context Audit.</p>
  <label>What did you try?
    <select id="task" autocomplete="off">
      <option value="">Choose a task</option>
      <option>Understand token usage</option>
      <option>Estimate API costs</option>
      <option>Find repeated output</option>
      <option>Compare test outcomes</option>
      <option>Review retries</option>
      <option>Print a report</option>
    </select>
  </label>
  <label>Could you finish?
    <select id="outcome" autocomplete="off">
      <option value="">Choose an outcome</option>
      <option>Yes, without help</option>
      <option>Yes, with help</option>
      <option>Partly</option>
      <option>No</option>
    </select>
  </label>
  <label>What needs improvement?
    <select id="area" autocomplete="off">
      <option value="">Optional</option>
      <option>Labels and explanations</option>
      <option>Accuracy or coverage</option>
      <option>Sorting and filters</option>
      <option>Layout and readability</option>
      <option>Keyboard access</option>
      <option>Performance</option>
      <option>Privacy information</option>
    </select>
  </label>
  <label>Draft preview
    <textarea id="draft" readonly rows="5" spellcheck="false"
      placeholder="Choose a task and an outcome to create a draft."></textarea>
  </label>
  <div class="heading">
    <button id="clear-draft">Clear choices</button>
    <button id="select-draft" disabled>Select draft</button>
  </div>
  <p id="draft-tip" role="status">Review the text before sharing. Keep transcripts and reports private.</p>
</dialog>"""


SCRIPT = """
const feedback = document.querySelector('#feedback');
const choices = feedback.querySelectorAll('select');
const draft = document.querySelector('#draft');
const selectDraft = document.querySelector('#select-draft');
const tip = document.querySelector('#draft-tip');
const reminder = tip.textContent;
document.querySelector('#open-feedback').addEventListener('click', () => feedback.showModal());
document.querySelector('#dismiss').addEventListener('click', () => feedback.close());
function previewDraft() {
  const [task, outcome, area] = Array.from(choices, item => item.value);
  const lines = ['Context Audit VERSION', 'Task — ' + task, 'Outcome — ' + outcome];
  if (area) lines.push('Improve — ' + area);
  draft.value = task && outcome ? lines.join('\\n') : '';
  selectDraft.disabled = !draft.value;
  tip.textContent = reminder;
}
choices.forEach(item => item.addEventListener('change', previewDraft));
document.querySelector('#clear-draft').addEventListener('click', () => {
  choices.forEach(item => item.selectedIndex = 0);
  previewDraft();
  choices[0].focus();
});
selectDraft.addEventListener('click', () => {
  draft.focus();
  draft.select();
  tip.textContent = 'Use the Copy command to copy the selected text. Nothing has been submitted.';
});
""".replace("VERSION", __version__)


STYLE = """
#open-feedback { color:#4338ca; padding:8px; border-radius:8px }
#feedback { border:1px solid var(--line); border-radius:16px; max-width:min(460px,94vw);
            max-height:92vh; padding:22px; color:inherit; box-shadow:0 12px 64px #16225133 }
#feedback::backdrop { background:#151b3259 }
#feedback label { display:block; font-weight:600; margin:15px 0 }
#feedback select,#draft { appearance:auto; display:block; width:100%; margin-top:5px; font:inherit;
    font-weight:400; color:inherit; background:white; padding:9px; border:1px solid #bcc4d4; border-radius:8px }
#feedback button { padding:8px 12px; border-radius:8px }
#feedback #dismiss { font-size:22px; line-height:1 }
#feedback #draft { background:#f6f7fb; resize:vertical }
#select-draft { background:#4338ca; color:white }
#select-draft:disabled { background:#e9eaf4; color:#57627a; cursor:default }
#draft-tip { margin-top:12px }
@media(max-width:480px) {
  header .wrap { gap:3px }
  .brand { font-size:16px; gap:5px }
  .brand svg { width:25px }
  #print,#open-feedback { font-size:12px; padding:8px 5px }
  #feedback { padding:16px }
}
@media print { #feedback,#open-feedback { display:none !important } }
"""
