// Google Apps Script, installed on the blog's Gmail account (see README): starts the Publish
// workflow when the inbox has mail, since GitHub's own schedule doesn't fire for this repo.
// Needs a script property GITHUB_TOKEN: a fine-grained token for this repo with Actions: read and write.
const REPO = 'Stephan5/what-caught-my-eye';
const WAIT_MINUTES = 5; // a run takes about 2; don't queue another while the last one is still emptying the inbox

function checkInbox() {
  if (GmailApp.getInboxThreads(0, 1).length === 0) return;
  const props = PropertiesService.getScriptProperties();
  if (Date.now() - Number(props.getProperty('LAST_STARTED') || 0) < WAIT_MINUTES * 60 * 1000) return;
  const res = UrlFetchApp.fetch(`https://api.github.com/repos/${REPO}/actions/workflows/publish.yml/dispatches`, {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + props.getProperty('GITHUB_TOKEN'), Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'master' }),
    muteHttpExceptions: true,
  });
  if (res.getResponseCode() !== 204) throw new Error(`GitHub answered ${res.getResponseCode()}: ${res.getContentText()}`);
  props.setProperty('LAST_STARTED', String(Date.now()));
}

// Run once by hand: checks the inbox every minute from then on.
function setUp() {
  ScriptApp.getProjectTriggers().forEach((t) => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('checkInbox').timeBased().everyMinutes(1).create();
}
