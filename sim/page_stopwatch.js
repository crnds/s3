// sim/page_stopwatch.js -- Stopwatch page (src/page_stopwatch.cpp twin).

// ── STATE ─────────────────────────────────────────────────────
// Time comes from simNowMs() like all draw code, so fixtures freeze it.
const SW = { running: false, baseMs: 0, startedMs: 0, lastTickMs: 0 };
const SW_BTN_X = [SW_BTN_X0, SW_BTN_X1, SW_BTN_X2];
const SW_BTN_W = [SW_BTN_W0, SW_BTN_W1, SW_BTN_W2];

function swElapsed(now) { return SW.baseMs + (SW.running ? now - SW.startedMs : 0); }
function swPaused() { return !SW.running && SW.baseMs > 0; }
function stopwatchButtonEnabled(i) {
  if (i === 0) return !swPaused();
  if (i === 1) return swPaused();
  return SW.running || SW.baseMs > 0;
}
function stopwatchHit(x, y) {
  if (y < SW_BTN_Y || y >= SW_BTN_Y + SW_BTN_H) return -1;
  for (let i = 0; i < 3; i++) if (x >= SW_BTN_X[i] && x < SW_BTN_X[i] + SW_BTN_W[i]) return i;
  return -1;
}
function stopwatchPress(i, now) {
  if (!stopwatchButtonEnabled(i)) return;
  if (i === 2) { SW.running = false; SW.baseMs = 0; }
  else if (SW.running) { SW.baseMs += now - SW.startedMs; SW.running = false; }  // Stop
  else { SW.startedMs = now; SW.running = true; }                                // Start / Resume
}

// ── DRAW ──────────────────────────────────────────────────────
function swReadoutTop() {
  const timerH = fontLineH(TOK_TYPE_DISPLAY), capH = fontLineH(TOK_TYPE_CAPTION);
  return SW_CARD_Y + Math.trunc((SW_CARD_H - (timerH + TOK_SPACE_SM + capH)) / 2);
}
function drawStopwatchReadout(now) {
  const top = swReadoutTop(), timerH = fontLineH(TOK_TYPE_DISPLAY);
  gfx.fillRect(SW_CARD_X + TOK_SPACE_CARD_PAD, top, SW_CARD_W - 2 * TOK_SPACE_CARD_PAD, timerH, TOK_COLOR_SURFACE_CARD);
  drawTextC(TOK_TYPE_DISPLAY, SW_CARD_X + Math.trunc(SW_CARD_W / 2), top, fmtStopwatch(swElapsed(now)), TOK_COLOR_TEXT_PRIMARY);
}
function drawStopwatchButton(i, label, primary) {
  const on = stopwatchButtonEnabled(i);
  const pressed = on && NAV.pressedId === 'stopwatch' && NAV.pressedIndex === i;
  let fill = TOK_COLOR_SURFACE_CARD, ink = TOK_COLOR_TEXT_TERTIARY;
  if (on && primary) { fill = pressed ? TOK_COLOR_ACCENT_PRESSED : TOK_COLOR_ACCENT; ink = TOK_COLOR_TEXT_ON_ACCENT; }
  else if (on) { fill = pressed ? TOK_COLOR_FILL_PRESSED : TOK_COLOR_SURFACE_CARD; ink = TOK_COLOR_TEXT_PRIMARY; }
  drawCardSurface(SW_BTN_X[i], SW_BTN_Y, SW_BTN_W[i], SW_BTN_H, fill);
  drawTextC(TOK_TYPE_HEADLINE, SW_BTN_X[i] + Math.trunc(SW_BTN_W[i] / 2),
            SW_BTN_Y + Math.trunc((SW_BTN_H - fontLineH(TOK_TYPE_HEADLINE)) / 2), label, ink);
}
function drawStopwatchPage() {
  const now = simNowMs();
  drawCard(SW_CARD_X, SW_CARD_Y, SW_CARD_W, SW_CARD_H);
  drawSectionLabel(SW_CARD_X + TOK_SPACE_CARD_PAD, SW_CARD_Y + TOK_SPACE_CARD_PAD, 'STOPWATCH');
  drawStopwatchReadout(now);
  const state = SW.running ? 'Running' : swPaused() ? 'Paused' : 'Ready';
  drawTextC(TOK_TYPE_CAPTION, SW_CARD_X + Math.trunc(SW_CARD_W / 2), swReadoutTop() + fontLineH(TOK_TYPE_DISPLAY) + TOK_SPACE_SM,
            state, SW.running ? TOK_COLOR_ACCENT : TOK_COLOR_TEXT_SECONDARY);
  drawStopwatchButton(0, SW.running ? 'Stop' : 'Start', !swPaused());
  drawStopwatchButton(1, 'Resume', swPaused());
  drawStopwatchButton(2, 'Reset', false);
}
// The fast path (main.js tick): repaint only the readout while running.
function stopwatchTick(now) {
  if (!SW.running || STATE.currentPage !== STOPWATCH_PAGE) return false;
  if (now - SW.lastTickMs < 30) return false;
  SW.lastTickMs = now;
  drawStopwatchReadout(simNowMs());
  return true;
}
