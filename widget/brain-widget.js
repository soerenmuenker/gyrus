// gyrus brain widget for the Scriptable app (https://scriptable.app).
// Contains no host and no token: both are stored in the Scriptable Keychain on first run.
// Run this script once inside Scriptable to set them up, then add a Scriptable widget
// to the Home Screen and choose this script.

const KEY_HOST = "gyrus_host";
const KEY_TOKEN = "gyrus_token";
const MIN = 50, MAX = 150;

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const mix = (a, b, t) => a.map((x, i) => Math.round(x + (b[i] - x) * t));
const color = (c) => new Color("#" + c.map((x) => x.toString(16).padStart(2, "0")).join(""));

function cleanHost(input) {
  return input.trim().replace(/^https?:\/\//i, "").replace(/\/+$/, "");
}

async function setup() {
  const a = new Alert();
  a.title = "gyrus setup";
  a.message = "Host without https://, and your API token. Both stay in this device's Keychain.";
  a.addTextField("host, e.g. gyrus.example.org", Keychain.contains(KEY_HOST) ? Keychain.get(KEY_HOST) : "");
  a.addSecureTextField("API token");
  a.addAction("Save");
  a.addCancelAction("Cancel");
  if ((await a.presentAlert()) !== 0) return false;
  const host = cleanHost(a.textFieldValue(0));
  const token = a.textFieldValue(1).trim();
  if (!host || !token) return false;
  Keychain.set(KEY_HOST, host);
  Keychain.set(KEY_TOKEN, token);
  return true;
}

async function fetchData() {
  const req = new Request(`https://${Keychain.get(KEY_HOST)}/api/widget`);
  req.headers = { Authorization: `Bearer ${Keychain.get(KEY_TOKEN)}` };
  req.timeoutInterval = 15;
  const data = await req.loadJSON();
  if (req.response.statusCode !== 200) throw new Error("HTTP " + req.response.statusCode);
  return data;
}

function message(text) {
  const w = new ListWidget();
  w.backgroundColor = new Color("#fdf2f4");
  const t = w.addText(text);
  t.font = Font.systemFont(12);
  t.textColor = new Color("#4a2c36");
  return w;
}

function build(d) {
  const w = new ListWidget();
  w.backgroundColor = new Color("#fdf2f4");
  w.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000);

  const t = clamp((d.size - MIN) / (100 - MIN), 0, 1);
  const tint = color(mix([160, 156, 160], [226, 120, 150], t));
  const px = 56 * clamp(d.size / 100, 0.5, 1.5);

  const row = w.addStack();
  row.centerAlignContent();
  const sym = SFSymbol.named("brain");
  sym.applyFont(Font.systemFont(px));
  const img = row.addImage(sym.image);
  img.tintColor = tint;
  img.imageSize = new Size(px * 1.1, px);
  row.addSpacer();
  row.addText(d.emoji_state).font = Font.systemFont(24);

  w.addSpacer(4);
  const size = w.addText(d.size.toFixed(1));
  size.font = Font.boldRoundedSystemFont(28);
  size.textColor = new Color("#4a2c36");

  const mins = w.addText(`🏃 ${d.exercise_min}   📱 ${Math.round(d.scroll_min)}`);
  mins.font = Font.mediumSystemFont(13);
  mins.textColor = new Color("#8a6a74");
  return w;
}

async function main() {
  if (!Keychain.contains(KEY_HOST) || !Keychain.contains(KEY_TOKEN)) {
    if (config.runsInWidget) return message("Open the gyrus script in Scriptable to set it up.");
    if (!(await setup())) return null;
  } else if (!config.runsInWidget) {
    const m = new Alert();
    m.title = "gyrus";
    m.addAction("Preview widget");
    m.addAction("Change host / token");
    m.addCancelAction("Close");
    const choice = await m.presentAlert();
    if (choice === 1) await setup();
    else if (choice < 0) return null;
  }
  try {
    return build(await fetchData());
  } catch (e) {
    return message("gyrus: could not load (" + e.message + ")");
  }
}

const widget = await main();
if (widget) {
  if (config.runsInWidget) Script.setWidget(widget);
  else await widget.presentSmall();
}
Script.complete();
