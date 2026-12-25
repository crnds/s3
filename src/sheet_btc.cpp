// BTC sheet; twin: sim/sheet_btc.js.
#include "state.h"
#include "pages_common.h"

// ── BTC SHEET ──────────────────────────────────────────────
// Tap the Status page's BTC card. Read-only and no close glyph, like Weather:
// the price card in the Weather hero's box, then the last 24h as one line.
static const int BTC_HERO_X = TOK_LAYOUT_CONTENT_X0, BTC_HERO_Y = TOK_LAYOUT_CONTENT_Y0;
static const int BTC_HERO_W = TOK_LAYOUT_CONTENT_W, BTC_HERO_H = 64;
static const int BTC_CHART_Y = BTC_HERO_Y + BTC_HERO_H + TOK_SPACE_GUTTER;             // 80
static const int BTC_CHART_H = TOK_LAYOUT_OVERLAY_CONTENT_Y1 - BTC_CHART_Y;            // 232
static const int BTC_PLOT_X0 = BTC_HERO_X + TOK_SPACE_CARD_PAD;                        // 20
static const int BTC_PLOT_Y0 = BTC_CHART_Y + TOK_SPACE_LG;                             // 96: the high's gridline
static const int BTC_PLOT_Y1 = BTC_CHART_Y + BTC_CHART_H - TOK_SPACE_LG;               // 296: the low's
static const int BTC_LABEL_R = BTC_HERO_X + BTC_HERO_W - TOK_SPACE_CARD_PAD;           // 460
static const int BTC_DOT_R = 4;

// 24h line, ported from btcticker's chart.js drawLine(): high / middle / low
// gridlines, the line over a dim area, a dot on the live price. The labels keep
// a gutter of their own on the right, so the line never runs under them.
static void drawBtcChart() {
  const int n = STATE.btcChartCount;
  int32_t lo = STATE.btcChart[0], hi = lo;
  for (int i = 1; i < n; i++) {
    lo = min(lo, STATE.btcChart[i]);
    hi = max(hi, STATE.btcChart[i]);
  }
  const String labels[3] = {fmtBtc(hi), fmtBtc((hi + (double)lo) / 2), fmtBtc(lo)};
  int labelW = 0;
  for (const String& s : labels) labelW = max(labelW, textW(TOK_TYPE_NUMERAL_SM, s));
  const int plotW = BTC_LABEL_R - labelW - TOK_SPACE_MD - BTC_PLOT_X0;
  for (int i = 0; i < 3; i++) {
    const int y = BTC_PLOT_Y0 + i * (BTC_PLOT_Y1 - BTC_PLOT_Y0) / 2;
    g->fillRect(BTC_PLOT_X0, y, plotW, 1, TOK_COLOR_SEPARATOR);
    drawTextR(TOK_TYPE_NUMERAL_SM, BTC_LABEL_R, y - TOK_LINE_CAPTION / 2, labels[i], TOK_COLOR_TEXT_SECONDARY);
  }
  const float span = hi > lo ? hi - lo : 1;  // a dead-flat market must not divide by 0
  float ys[BTC_CHART_N];
  for (int i = 0; i < n; i++) ys[i] = BTC_PLOT_Y1 - (STATE.btcChart[i] - lo) / span * (BTC_PLOT_Y1 - BTC_PLOT_Y0);
  aaPlotLine(BTC_PLOT_X0, plotW, ys, n, BTC_PLOT_Y1, TOK_COLOR_DATA_BTC, TOK_COLOR_DATA_BTC_AREA);
  aaFillCircle(BTC_PLOT_X0 + plotW - 1, (int)(ys[n - 1] + 0.5f), BTC_DOT_R, TOK_COLOR_DATA_BTC);
}

void drawBtcPage() {
  drawCard(BTC_HERO_X, BTC_HERO_Y, BTC_HERO_W, BTC_HERO_H);
  const int logoX = BTC_HERO_X + TOK_SPACE_CARD_PAD + BTC_LOGO_R;
  drawBtcLogo(logoX, BTC_HERO_Y + BTC_HERO_H / 2);
  const int priceX = logoX + BTC_LOGO_R + 1 + TOK_SPACE_SM;
  const int priceY = BTC_HERO_Y + (BTC_HERO_H - fontLineH(TOK_TYPE_DISPLAY)) / 2;
  const bool havePrice = STATE.btcPrice >= 0;
  // Stale: secondary, as the limit cards' numerals.
  const int metaX = drawText(TOK_TYPE_NUMERAL_HERO, priceX, priceY, fmtBtc(STATE.btcPrice),
                             !havePrice ? TOK_COLOR_TEXT_TERTIARY : dataStale() ? TOK_COLOR_TEXT_SECONDARY : TOK_COLOR_TEXT_PRIMARY) + TOK_SPACE_LG;
  if (havePrice && !isnan(STATE.btcChangePct)) {
    const int metaY = BTC_HERO_Y + (BTC_HERO_H - (TOK_LINE_BODY + TOK_LINE_CAPTION)) / 2;
    drawText(TOK_TYPE_NUMERAL_MD, metaX, metaY, fmtChangePct(STATE.btcChangePct),
             STATE.btcChangePct < 0 ? TOK_COLOR_STATUS_ERROR : TOK_COLOR_STATUS_SUCCESS);
    drawText(TOK_TYPE_CAPTION, metaX, metaY + TOK_LINE_BODY, "24h", TOK_COLOR_TEXT_SECONDARY);
  }

  drawCard(BTC_HERO_X, BTC_CHART_Y, BTC_HERO_W, BTC_CHART_H);
  if (STATE.btcChartCount >= 2) drawBtcChart();
  else drawEmptyState(BTC_HERO_X + BTC_HERO_W / 2, BTC_CHART_Y, BTC_CHART_H, "No chart yet",
                      "The 24h line arrives with the next update", false);
}
