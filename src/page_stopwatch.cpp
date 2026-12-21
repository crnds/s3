// Stopwatch page (page 8): a big MM:SS:CC readout over three buttons.
// Twin: sim/page_stopwatch.js. design.md section 11.24.
#include "state.h"
#include "pages_common.h"

// ── STATE (core 1 only: loop() draws and handles touch, nothing else reads it) ──
static bool swRunning = false;
static uint32_t swBaseMs = 0;     // time banked by earlier runs
static uint32_t swStartedMs = 0;  // millis() when the current run began

static uint32_t swElapsed(uint32_t now) { return swBaseMs + (swRunning ? now - swStartedMs : 0); }
static bool swPaused() { return !swRunning && swBaseMs > 0; }

// ── GEOMETRY (layout.h SW_*) ───────────────────────────────
// Card y 8..211 over a row of three 56px buttons y 220..275 (clear of the
// strip's targets, which start at y 280). Button x: 149 + 8 + 150 + 8 + 149.
static const int SW_BTN_X[3] = {SW_BTN_X0, SW_BTN_X1, SW_BTN_X2};
static const int SW_BTN_W[3] = {SW_BTN_W0, SW_BTN_W1, SW_BTN_W2};

// Start/Stop is live unless the watch is paused (Resume owns that case);
// Resume only while paused; Reset once there is time to clear.
bool stopwatchButtonEnabled(int i) {
  if (i == 0) return !swPaused();
  if (i == 1) return swPaused();
  return swRunning || swBaseMs > 0;
}

int stopwatchHit(int x, int y) {
  if (y < SW_BTN_Y || y >= SW_BTN_Y + SW_BTN_H) return -1;
  for (int i = 0; i < 3; i++)
    if (x >= SW_BTN_X[i] && x < SW_BTN_X[i] + SW_BTN_W[i]) return i;
  return -1;
}

void stopwatchPress(int i, uint32_t now) {
  if (!stopwatchButtonEnabled(i)) return;
  if (i == 2) {
    swRunning = false;
    swBaseMs = 0;
  } else if (swRunning) {  // Stop
    swBaseMs += now - swStartedMs;
    swRunning = false;
  } else {                 // Start (from zero) or Resume (from the banked time)
    swStartedMs = now;
    swRunning = true;
  }
}

// ── DRAW ───────────────────────────────────────────────────
static void drawReadout(uint32_t now) {
  char buf[FMT_BUF_MIN];
  fmtStopwatchBuf(buf, sizeof(buf), swElapsed(now));
  const int timerH = fontLineH(TOK_TYPE_DISPLAY), capH = fontLineH(TOK_TYPE_CAPTION);
  const int top = SW_CARD_Y + (SW_CARD_H - (timerH + TOK_SPACE_SM + capH)) / 2;
  // Repaint just the readout's band inside the card: what the fast tick redraws.
  g->fillRect(SW_CARD_X + TOK_SPACE_CARD_PAD, top, SW_CARD_W - 2 * TOK_SPACE_CARD_PAD, timerH, TOK_COLOR_SURFACE_CARD);
  drawTextC(TOK_TYPE_DISPLAY, SW_CARD_X + SW_CARD_W / 2, top, buf, TOK_COLOR_TEXT_PRIMARY);
}

static void drawButton(int i, const char* label, bool primary) {
  bool on = stopwatchButtonEnabled(i);
  bool pressed = on && pressedId == PRESS_STOPWATCH && pressedIndex == i;
  uint16_t fill = TOK_COLOR_SURFACE_CARD, ink = TOK_COLOR_TEXT_TERTIARY;
  if (on && primary) { fill = pressed ? TOK_COLOR_ACCENT_PRESSED : TOK_COLOR_ACCENT; ink = TOK_COLOR_TEXT_ON_ACCENT; }
  else if (on) { fill = pressed ? TOK_COLOR_FILL_PRESSED : TOK_COLOR_SURFACE_CARD; ink = TOK_COLOR_TEXT_PRIMARY; }
  drawCardSurface(SW_BTN_X[i], SW_BTN_Y, SW_BTN_W[i], SW_BTN_H, fill);
  drawTextC(TOK_TYPE_HEADLINE, SW_BTN_X[i] + SW_BTN_W[i] / 2, SW_BTN_Y + (SW_BTN_H - fontLineH(TOK_TYPE_HEADLINE)) / 2,
            label, ink);
}

void drawStopwatchPage() {
  uint32_t now = millis();
  drawCard(SW_CARD_X, SW_CARD_Y, SW_CARD_W, SW_CARD_H);
  drawSectionLabel(SW_CARD_X + TOK_SPACE_CARD_PAD, SW_CARD_Y + TOK_SPACE_CARD_PAD, "STOPWATCH");
  drawReadout(now);
  const int timerH = fontLineH(TOK_TYPE_DISPLAY), capH = fontLineH(TOK_TYPE_CAPTION);
  const int top = SW_CARD_Y + (SW_CARD_H - (timerH + TOK_SPACE_SM + capH)) / 2;
  const char* state = swRunning ? "Running" : swPaused() ? "Paused" : "Ready";
  drawTextC(TOK_TYPE_CAPTION, SW_CARD_X + SW_CARD_W / 2, top + timerH + TOK_SPACE_SM, state,
            swRunning ? TOK_COLOR_ACCENT : TOK_COLOR_TEXT_SECONDARY);
  drawButton(0, swRunning ? "Stop" : "Start", !swPaused());
  drawButton(1, "Resume", swPaused());
  drawButton(2, "Reset", false);
}

// The fast path: while it runs the hundredths change every ~33ms, so loop()
// repaints only the readout band and presents (render() stays 1 Hz).
bool stopwatchTick(uint32_t now) {
  if (!swRunning || currentPage != STOPWATCH_PAGE) return false;
  static uint32_t lastMs = 0;
  if (now - lastMs < 30) return false;
  lastMs = now;
  drawReadout(now);
  return true;
}
