// Claude Code token usage dashboard for the JC3248W535EN (ESP32-S3, 3.5"
// 480x320). A port of ~/cyd's CYD firmware: same Mac server contract
// (/api/usage), same pages, settings, offline/cat behaviour and two-core
// split -- re-laid out for the bigger panel, with anti-aliased fonts, a
// TE-synced full-frame present, native-rate cat GIFs and page slides.
//
// This file holds the frame/state object definitions, setup(), loop(), the
// touch router and networkTask(); everything else is split into format.cpp,
// net.cpp, sd_store.cpp, pages.cpp, gif_player.cpp, settings.cpp,
// ap_setup.cpp, display.cpp, touch_axs.cpp and fonts.cpp, all declared through
// state.h.
#include "state.h"
#include "cats_embed.h"
#include "alerts.h"
#include "serial_debug.h"
#include "screen_sleep.h"

// ── FRAME ──────────────────────────────────────────────────
// Off-screen frame (480x320 RGB565, 300KB in PSRAM): every page is composed
// here and handed to the panel in one TE-synced present, so redraws never
// flash. There is no panel-direct fallback -- the AXS15231B only takes whole
// frames -- so a failed allocation at boot is fatal (logged, then restart).
LGFX_Sprite frame;
lgfx::LovyanGFX* g = &frame;

// ── STATE ──────────────────────────────────────────────────
// Non-const: overridable from flash (see sd_store.cpp's loadRuntimeConfig).
// cfgPollIntervalSec is the user's preference; POLL_INTERVAL_MS is the
// effective cadence networkTask reads every cycle (Battery Save may stretch it).
volatile uint32_t cfgPollIntervalSec = 20;
volatile uint32_t POLL_INTERVAL_MS = 20000;

UsageState STATE;

int currentPage = 0;
int cfgBootPage = 0;  // which page currentPage starts on; overridable via flash "boot_page"
int cfgLastPage = 0;  // last page shown before the most recent restart; flash "last_page"
bool weatherPageOpen = false;  // Weather sheet (tap the status page's weather card)
bool btcPageOpen = false;      // BTC sheet (tap the status page's BTC card)
bool devicePageOpen = false;   // Device Stats sheet (tap the status strip's health glyphs)
SettingsScreen settingsScreen = SET_OFF;
int settingsScrollOffset = 0;  // vertical scroll position (px) of the SET_LIST list
int settingsLeafIndex = -1;    // index into SETTINGS[] currently open in SET_LEAF
uint32_t confirmArmedMs = 0;
int confirmArmedRow = -1;
volatile uint32_t lastPollMs = 0;
uint32_t lastTouchMs = 0;
volatile bool screenSleeping = false;

// ── PIXEL SHIFT (anti image-retention) ─────────────────────
// Applied at present time by display.cpp, so a step needs only a re-present,
// never a redraw.
uint32_t cfgShiftStepMs = 180000;  // dwell per step; flash "pixel_shift_min", 0 disables
uint8_t shiftIdx = 0;
int shiftX = 0, shiftY = 0;
uint32_t lastShiftMs = 0;
bool shiftDirty = false;

// CPU load estimate: no FreeRTOS runtime stats in the Arduino build, so this
// is the render loop's duty cycle -- work time per pass vs the pass period,
// minus time spent idle waiting on the panel's TE edge -- smoothed with an EMA.
float cpuPercentAvg = 0;
static bool touchWasDown = false;
static int32_t lastTouchX = -1, lastTouchY = -1;  // last awake touch point (sleep-ghost filter)
bool wifiOk = false;
volatile bool connected = false;  // did the most recent fetch reach the server?
volatile bool fixtureMode = false;  // serial 'F' loaded canned data: polling is frozen until 'f'
volatile long fixtureEpoch = 0;  // the wall clock fixtureMode holds still

// Guards every read/write of the shared UsageState between the render loop
// (core 1) and the network task (core 0). See state.h for the locking contract.
SemaphoreHandle_t stateMutex = nullptr;
SemaphoreHandle_t sdMutex = nullptr;

// Runtime overrides for the compiled config.h defaults, loaded from internal
// flash (NVS, see sd_store.cpp's loadRuntimeConfig()).
String cfgWifiSsid = WIFI_SSID;
String cfgWifiPassword = WIFI_PASSWORD;
String cfgServerHost = SERVER_HOST;
int cfgServerPort = SERVER_PORT;
int cfgBrightness = 200;   // 0-255 panel backlight; overridable via flash
// Night mode: fixed 23:00-07:00 schedule (Bangkok has no DST, so tm_hour is
// already local), dims to a fixed 25% while on. Checked once/sec in loop().
bool cfgNightModeOn = false;
// flash "battery_save": 0=OFF, 1=ON, 2=AUTO (follow Mac). serverBatterySave is
// the last live power.battery_save.
volatile int cfgBatterySaveMode = BATTERY_SAVE_AUTO;
volatile bool serverBatterySave = false;
bool cfgShowCountdown = true;  // default on; flash "show_countdown"
bool cfgShowAqi = true;        // default on; flash "show_aqi"
bool cfgHourlyFlash = true;    // default on; flash "hourly_flash"
bool cfgShowProgress = true;   // default on; flash "show_progress"
bool cfgReduceMotion = false;  // default off; flash "reduce_motion"
bool cfgLightMode = false;    // default Dark; flash "light_mode"
bool cfgHighContrast = false;  // default off; flash "high_contrast"
int cfgTapVol = TAP_VOL_DEFAULT;      // 0..SOUND_VOL_MAX; flash "tap_level"
int cfgAlertVol = ALERT_VOL_DEFAULT;  // 0..SOUND_VOL_MAX; flash "sound_level"
bool cfgHourlyChime = true;    // default on; flash "hourly_chime"
bool cfgClaudeDing = true;     // default on; flash "claude_ding"
bool cfgSoundAlerts = true;    // default on; flash "sound_alerts"
bool cfgMuteSleep = true;      // default on; flash "mute_sleep"
bool cfgAutoSleep = true;      // default on; flash "auto_sleep" (Mon-Fri 09:30-21:00 awake)
bool cfgMuteNight = true;      // default on; flash "mute_night"
bool nightDimActive = false;
// Generic Settings-page persistence queue, drained by networkTask (core 0)
// so the flash write never happens on the render core.
volatile bool pendingConfigSave = false;
volatile uint8_t pendingConfigKeyId = 0;
volatile int32_t pendingConfigValue = 0;
volatile bool pendingForgetWifi = false;
volatile bool pendingRestart = false;  // see state.h -- drained by networkTask, not called directly
int cfgScreenRotation = 1;  // 1 = normal, 3 = flipped 180 (see settings.cpp's Rotation)

// Both thresholds below are WALL-CLOCK, deliberately not counted in poll
// cycles: Poll Interval is settable from 5s to 5min and Battery Save floors it
// to 120s, so a cycle count silently divides any threshold by the interval
// (the CYD's old "3 cycles" offline trigger was a 15-second hair trigger at
// the 5s setting). millis() compared with unsigned subtraction handles the
// ~49-day rollover.

// millis() of the last poll that found WiFi down, 0 when WiFi is up.
uint32_t wifiDownSinceMs = 0;
// ~15 min of continuous WiFi loss -> self-reboot, at any poll interval.
const uint32_t RESTART_AFTER_WIFI_DOWN_MS = 900000UL;

// millis() of the last *successful* poll. Once this is more than
// OFFLINE_AFTER_MS in the past, STATE.haveData is forced back to false,
// switching the display to the cat/offline screen. Left at 0 on purpose: a
// board that never reaches the Mac goes offline OFFLINE_AFTER_MS after boot.
volatile uint32_t lastFetchSuccessMs = 0;
// The offline grace is max(OFFLINE_AFTER_MS, 3 poll intervals): timing.h.
static inline uint32_t offlineAfterMs() { return offlineAfterMsFor(POLL_INTERVAL_MS); }

// ── NETWORK TASK ───────────────────────────────────────────
// All blocking I/O (usage poll -- which also carries BTC/weather -- mDNS,
// WiFi reconnect, SD writes) runs here on core 0, so loop() on core 1 keeps
// sampling touch and repainting even while a fetch stalls. Only the brief
// STATE copies inside the fetch helpers take stateMutex.
void networkTask(void* param) {
  uint32_t lastUsagePollMs = 0;
  uint32_t lastHeapLogMs = 0;
  bool lowHeapLogged = false;
  otaBoot();  // hashes the running image (~0.1s): before the first poll, off core 1
  for (;;) {
    uint32_t now = millis();

    // Black-box heartbeat: free internal heap + uptime to /diag_log.csv
    // hourly, plus a one-shot warning the first time it dips below 20KB.
    uint32_t freeInternal = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
    if (now - lastHeapLogMs >= 3600000UL) {
      lastHeapLogMs = now;
      logDiag((String("heap free=") + freeInternal + " psram_free=" + ESP.getFreePsram() +
               " uptime_min=" + (now / 60000)).c_str());
    }
    if (freeInternal < 20000 && !lowHeapLogged) {
      lowHeapLogged = true;
      logDiag((String("low_heap free=") + freeInternal).c_str());
    }

    if (fixtureMode) {
      // Canned data (serial 'F'): never poll, keep the data "just fetched" so
      // countdowns hold still and nothing goes stale or offline, and hold the
      // clock at the fixture's instant.
      connected = true;
      STATE.haveData = true;
      lastFetchSuccessMs = now;
      struct timeval frozen = { (time_t)fixtureEpoch, 0 };  // the simulator's clock is frozen too
      settimeofday(&frozen, nullptr);
      lockState();
      STATE.lastFetchOkMs = now;
      unlockState();
    } else if (now - lastUsagePollMs >= POLL_INTERVAL_MS) {
      lastUsagePollMs = now;
      lastPollMs = now;  // drives the footer progress line on the render side
      // FAT bookkeeping for Device Stats, paced by wall time, not poll rate.
      static uint32_t lastCapacityRefreshMs = 0;
      if (STATE.sdOk && (lastCapacityRefreshMs == 0 ||
                         now - lastCapacityRefreshMs >= SD_PERSIST_MIN_MS)) {
        lastCapacityRefreshMs = now;
        refreshSdCapacityCache();
      }
      if (WiFi.status() == WL_CONNECTED) {
        wifiOk = true;
        if (wifiDownSinceMs != 0) {
          logDiag(("wifi_recovered after " + String((now - wifiDownSinceMs) / 1000) + "s").c_str());
          wifiDownSinceMs = 0;
        }
        ensureMdns();
        connected = fetchUsage();
      } else {
        wifiOk = false;
        if (wifiDownSinceMs == 0) {
          wifiDownSinceMs = now;
          logDiag("wifi_down");
        }
        connected = false;
        mdnsStarted = false;       // re-init mDNS once WiFi returns
        WiFi.reconnect();
        if (now - wifiDownSinceMs >= RESTART_AFTER_WIFI_DOWN_MS) {
          logDiag("restart_wifi_timeout");
          ESP.restart();
        }
      }

      // A failed poll covers both WiFi down and WiFi up but the Mac
      // unreachable. haveData is otherwise sticky-true, so this is the only
      // thing that ever flips the display back to the offline/cat screen.
      bool hadData = STATE.haveData;
      if (connected) {
        STATE.haveData = true;
        lastFetchSuccessMs = now;
        pollOkSeq++;  // one pace sweep on the render side
      } else if (now - lastFetchSuccessMs >= offlineAfterMs()) {
        STATE.haveData = false;
      } else if (!STATE.haveData && STATE.sdOk) {
        // Still inside the grace window with nothing to show yet (cold boot
        // against an unreachable Mac): fall back to the SD cache.
        STATE.haveData = loadCachedUsage();
      }
      pollAlerts(connected, hadData && !STATE.haveData);
      otaAfterPoll(connected);  // may install a new build and restart
    }

    if (pendingConfigSave) {
      pendingConfigSave = false;
      saveIntConfigToFlash(CONFIG_KEY_NAMES[pendingConfigKeyId], pendingConfigValue);
    }

    if (pendingForgetWifi) {
      pendingForgetWifi = false;
      forgetWifiFromFlash();
      ESP.restart();  // only after the erase above has actually landed in flash
    }

    if (pendingOtaInstall) otaInstall();  // Settings > Firmware > Update now

    if (pendingRestart) {
      pendingRestart = false;
      ESP.restart();  // drained here (core 0), never between this task's own SD ops
    }

    vTaskDelay(pdMS_TO_TICKS(100));
  }
}

// ── SETUP / LOOP ───────────────────────────────────────────
void setup() {
  Serial.begin(115200);
  Serial.setTxBufferSize(16384);

  // Create before any fetch: applyUsageJson locks it even during setup's
  // single-threaded initial fetch (uncontended there).
  stateMutex = xSemaphoreCreateMutex();
  sdMutex = xSemaphoreCreateMutex();  // must exist before the first logDiag/SD access below
  randomSeed(esp_random());           // so the cat picked on the cat pages differs each boot

  if (!displayBegin()) Serial.println("[display] panel init FAILED");
  touchBegin();
  fontsBegin();

  frame.setPsram(true);
  frame.setColorDepth(16);
  if (!frame.createSprite(SCREEN_W, SCREEN_H)) {
    Serial.println("[frame] sprite alloc FAILED -- restarting");
    delay(2000);
    ESP.restart();
  }
  loadThemeEarly();  // NVS only: the first frame must already be in the saved theme
  frame.fillScreen(TOK_COLOR_BG_CANVAS);
  presentFrame();
  // Backlight only after a real frame is on the panel (never light raw GRAM).
  backlightFadeTo(200, 0);  // provisional; re-applied from flash once loadRuntimeConfig() runs

  // TF card on SD_MMC, 1-bit (the board wires CLK/CMD/D0 only). Attempted
  // once: SD I/O is blocking, so a flaky card must not stall the poll loop.
  SD_MMC.setPins(S3_SD_CLK, S3_SD_CMD, S3_SD_D0);
  STATE.sdOk = SD_MMC.begin("/sdcard", true, false, SDMMC_FREQ_HIGHSPEED);
  if (!STATE.sdOk) STATE.sdOk = SD_MMC.begin("/sdcard", true, false, SDMMC_FREQ_DEFAULT);
  refreshSdCapacityCache();  // seed Device Stats before the first render(); still single-threaded here

  // Settings/config load from internal flash (NVS) -- unconditional, no SD needed.
  loadRuntimeConfig();
  audioInit();  // after the saved volume loads; the I2S channel then runs for good
  displaySetFlipped(cfgScreenRotation == 3);
  // AUTO resumes wherever the swipe cycle was before the last restart.
  currentPage = (cfgBootPage == BOOT_PAGE_AUTO) ? cfgLastPage : cfgBootPage;
  applyEffectiveBrightness();  // honor brightness (+ night mode) from flash
  if (STATE.sdOk) {
    loadEnvCache();     // show last-known BTC/weather immediately, before any live fetch
    loadWeatherCache(); // full Weather-page snapshot (hourly/daily) if present
    showBootSplash();   // optional /splash.bmp, briefly, before the WiFi spinner
    scanMovies();       // index /movies/*.mjpeg for the movie player page
  } else {
    Serial.println("[sd] card not found or failed to mount");
  }
  Serial.printf("[cats] %d GIF(s) embedded in firmware\n", EMBEDDED_CAT_COUNT);
  logDiag((String("boot reason=") + resetReasonStr()).c_str());

  // First-boot config portal: only when no WiFi SSID has ever been configured
  // (WIFI_SSID blank in config.h and none saved to flash).
  if (cfgWifiSsid.length() == 0) {
    runApSetup();  // blocks until configured, then restarts -- never returns
  }

  connectWifi();
  connected = fetchUsage();  // also carries BTC + weather from the Mac
  STATE.haveData = connected;
  if (connected) lastFetchSuccessMs = millis();  // start the offline grace window
  if (!connected && STATE.sdOk) STATE.haveData = loadCachedUsage();
  lastPollMs = millis();
  render();

  uint32_t flashUsed, flashTotal, ramUsed, ramTotal, psUsed, psTotal;
  Serial.printf("[device] flash=%d%% (%lu/%lu B) internal_ram=%d%% (%lu/%lu B) psram=%d%% (%lu/%lu B) TE=%lu\n",
                flashPercent(flashUsed, flashTotal), (unsigned long)flashUsed, (unsigned long)flashTotal,
                staticRamPercent(ramUsed, ramTotal), (unsigned long)ramUsed, (unsigned long)ramTotal,
                psramPercent(psUsed, psTotal), (unsigned long)psUsed, (unsigned long)psTotal,
                (unsigned long)displayTeCount());

  // Hand all blocking network I/O to core 0; loop() stays on core 1.
  xTaskCreatePinnedToCore(networkTask, "net", 8192, nullptr, 1, nullptr, 0);
}

// Target render-loop period: ~30 passes/sec, which is what the springs, the
// between-render top-ups and touch sampling run at. The GIF player paces
// itself inside that from each frame's own delay.
static const uint32_t LOOP_PERIOD_MS = 33;

// Asleep: no drawing, no presents, no GIF decode -- just watch for a press.
// The waking press is swallowed (it never reaches the screen).
static void loopWhileAsleep(uint32_t now) {
  int32_t sx = 0, sy = 0;
  bool down = touchRead(sx, sy);
  // After panel sleep the AXS15231B replays the last touch point once, at a
  // varying delay (seen at +7ms and +800ms). Its x,y equal the sleep tap's
  // exactly; a real finger never repeats the same pixel, so reject that point.
  bool ghost = down && sx == lastTouchX && sy == lastTouchY && now - sleepStartMs < 3000;
  if (down && !touchWasDown && !ghost && now - sleepStartMs > TOK_TOUCH_WAKE_GUARD_MS) {
    Serial.printf("[touch] wake x=%ld y=%ld\n", (long)sx, (long)sy);
    lastTouchMs = now;
    swallowUntilUp = true;
    exitScreenSleep();
  }
  touchWasDown = down;
  delay(SLEEP_LOOP_MS);
}

// Auto sleep: own 1s timer, edge-triggered. It sleeps the screen when the
// schedule (timing.h autoSleepWindow) turns to "asleep" and wakes it when it
// turns to "awake"; between edges a tap still wakes (and the sleep button still
// sleeps) as usual. The first check after boot counts as an edge, so a board
// powered on inside the window goes to sleep. No clock yet -> no action.
static void loopAutoSleep(uint32_t now) {
  static uint32_t lastCheckMs = 0;
  static int lastWanted = -1;
  if (!cfgAutoSleep || fixtureMode) { lastWanted = -1; return; }
  if (now - lastCheckMs < 1000) return;
  lastCheckMs = now;
  struct tm ti;
  if (!haveLocalTime(&ti)) return;
  int wanted = autoSleepWindow(ti.tm_wday, ti.tm_hour, ti.tm_min) ? 1 : 0;
  if (wanted == lastWanted) return;
  lastWanted = wanted;
  Serial.printf("[autosleep] %s\n", wanted ? "sleep" : "wake");
  if (wanted) enterScreenSleep();
  else exitScreenSleep();
}

// Night mode: own 1s timer, regardless of page/catMode/settings state; only
// touches brightness on a transition edge, as a 2s fade.
static void loopNightMode(uint32_t now) {
  static uint32_t lastNightCheckMs = 0;
  if (now - lastNightCheckMs >= 1000) {
    lastNightCheckMs = now;
    struct tm ti;
    if (haveLocalTime(&ti)) {
      bool inWindow = (ti.tm_hour >= 23 || ti.tm_hour < 7);
      if (inWindow != nightDimActive) {
        nightDimActive = inWindow;
        applyEffectiveBrightness(TOK_MOTION_BACKLIGHT_NIGHT_MS);
      }
    }
  }
}

// Hourly signal and chime.
static void loopHourlySignal(uint32_t now) {
  bool invertNow = false;
  time_t t = time(nullptr);
  if (t > 1700000000) {
    struct tm ti;
    localtime_r(&t, &ti);
    if (cfgHourlyFlash) invertNow = ti.tm_min == 0 && ti.tm_sec < 6 && ti.tm_sec % 2 == 0;
    // The chime rings once at hh:00:00 (Settings > Sound > Hourly chime).
    static int lastChimeHour = -1;
    if (ti.tm_min == 0 && ti.tm_sec < 3 && ti.tm_hour != lastChimeHour) {
      lastChimeHour = ti.tm_hour;
      audioPlay(SND_HOURLY);
    }
  }
  if (hourlyTestStartMs) {
    uint32_t el = now - hourlyTestStartMs;
    if (el < 6000) invertNow = (el / 1000) % 2 == 0;
    else hourlyTestStartMs = 0;
  }
  displaySetInvert(invertNow);
}

// Compose this pass's screen: sheets, media pages, or the 1 Hz render; the
// ambient tick tops up between renders. Sets needPresent when a present is due.
static void loopDraw(uint32_t now, bool offline, bool catMode, bool ambientDue,
                     uint32_t& lastAmbientMs, bool& needPresent) {
  if (navSheetOpen()) {
    // Sheets are drawn on entry / change. Device Stats is live (1 Hz), the BTC
    // sheet follows the polls; a
    // Settings toast is cleared when it expires.
    static uint32_t lastSheetRenderMs = 0;
    if (devicePageOpen && !navTransitionActive() && now - lastSheetRenderMs >= 1000) {
      lastSheetRenderMs = now;
      render();
      needPresent = false;
    }
    // BTC sheet: redrawn when a poll lands or the data goes stale.
    static uint32_t lastBtcKey = UINT32_MAX;
    const uint32_t btcKey = pollOkSeq * 2 + (dataStale() ? 1 : 0);
    if (btcPageOpen && !navTransitionActive() && btcKey != lastBtcKey) {
      lastBtcKey = btcKey;
      render();
      needPresent = false;
    }
    if (settingsScreen != SET_OFF && toastText[0] && (int32_t)(now - toastUntilMs) >= 0) {
      toastText[0] = 0;
      renderSettings();
    }
    // Settings > Firmware's "Updating 42%" while a download runs on core 0.
    static uint32_t lastOtaRenderMs = 0;
    static int lastOtaProgress = -1;
    if (settingsScreen != SET_OFF && otaState == OTA_INSTALLING && !navTransitionActive() &&
        otaProgress != lastOtaProgress && now - lastOtaRenderMs >= 500) {
      lastOtaRenderMs = now;
      lastOtaProgress = otaProgress;
      renderSettings();
    }
  } else if (catMode && navPageTransitionActive()) {
    // Sliding onto (or between) media pages: the incoming page is staged (a
    // poster or plate, nav.cpp) and the player opens on the first pass after
    // the slide lands -- a decode here would cost the slide its frame rate.
  } else if (catMode) {
    if (gifTick(offline)) needPresent = true;
    if (catPanePage(offline)) {
      static uint32_t lastStaticRenderMs = 0;
      if (now - lastStaticRenderMs >= 1000) {
        lastStaticRenderMs = now;
        lockState();
        drawMediaPageStatic();
        unlockState();
        gifPlayerRedrawOverlays(offline);
        needPresent = false;
        lastAmbientMs = now;
      } else if (ambientDue) {
        if (shineTick(now)) needPresent = true;
        if (progressTick(now)) needPresent = true;
        if (pulseTick(now)) needPresent = true;
      }
    }
  } else {
    // Repaint once a second for the local countdowns and the clock's second
    // hand (motion.ambient.maxHz); the sweep, pulse and hairline top up
    // between renders, on the ambient tick.
    static uint32_t lastRenderMs = 0;
    if (!navTransitionActive() && stopwatchTick(now)) needPresent = true;
    if (now - lastRenderMs >= 1000) {
      lastRenderMs = now;
      render();
      needPresent = false;
      lastAmbientMs = now;
    } else if (ambientDue) {
      if (progressTick(now)) needPresent = true;
      if (shineTick(now)) needPresent = true;
      if (pulseTick(now)) needPresent = true;
    }
  }
}

// Touch -> navigation, minus the press that woke the screen.
static void loopTouch(uint32_t now) {
  int32_t tx = 0, ty = 0;
  bool touchDown = touchRead(tx, ty);
  if (touchDown) { lastTouchX = tx; lastTouchY = ty; }
  if (swallowUntilUp) {
    if (!touchDown) swallowUntilUp = false;
  } else {
    navTouch(touchDown, tx, ty, now);
  }
  touchWasDown = touchDown;
  navTick(millis());
}

// Duty-cycle CPU estimate: busy time this pass (minus idle TE waits) vs the
// loop period, smoothed with an EMA; then sleeps out the rest of the period.
static void loopEndPass(uint32_t loopStartUs, uint32_t teWaitStart) {
  uint32_t busyUs = micros() - loopStartUs;
  uint32_t waitUs = teWaitAccumUs - teWaitStart;
  uint32_t workUs = busyUs > waitUs ? busyUs - waitUs : 0;
  uint32_t periodUs = max(busyUs, LOOP_PERIOD_MS * 1000);
  float sample = (float)workUs / periodUs * 100.0f;
  cpuPercentAvg = cpuPercentAvg * 0.9f + sample * 0.1f;

  uint32_t busyMs = busyUs / 1000;
  delay(busyMs < LOOP_PERIOD_MS ? LOOP_PERIOD_MS - busyMs : 1);
}

void loop() {
  uint32_t loopStartUs = micros();
  uint32_t teWaitStart = teWaitAccumUs;
  uint32_t now = millis();

  while (Serial.available()) serialCommand((char)Serial.read());
  backlightTick(now);

  loopAutoSleep(now);
  if (screenSleeping) { loopWhileAsleep(now); return; }

  // Cats own the screen on the cat pages, AND whenever offline.
  bool offline = !STATE.haveData;
  bool catMode = navCatLayout();
  navSyncCatMode(catMode);

  pixelShiftTick(now);
  if (cfgNightModeOn) loopNightMode(now);
  loopHourlySignal(now);

  bool needPresent = shiftDirty;

  // Ambient motion (breath, hairline, shine) is drawn and presented together on
  // one 8 Hz tick (motion.ambient.tick), never per pass: a present is a whole
  // ~16ms frame, so the loop rate cost the status page ~52% CPU. A 1 Hz render
  // draws all three itself, so it restarts the tick.
  static uint32_t lastAmbientMs = 0;
  bool ambientDue = now - lastAmbientMs >= (uint32_t)(TOK_MOTION_AMBIENT_TICK_MS * motionTimeScale);
  if (ambientDue) lastAmbientMs = now;

  loopDraw(now, offline, catMode, ambientDue, lastAmbientMs, needPresent);
  if (needPresent) presentFrame();

  loopTouch(now);
  loopEndPass(loopStartUs, teWaitStart);
}
