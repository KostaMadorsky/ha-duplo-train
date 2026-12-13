// DUPLO train cab card. Shipped with the duplo_train integration, which serves
// and registers it. One card controls one train, picked by device.
//   type: custom:duplo-train-card
//   device: <device id>
(() => {
  const DOMAIN = 'duplo_train';
  const LIGHTS = {
    off: '#3a3f47', white: '#ffffff', green: '#3ddc63', yellow: '#ffd21f',
    light_blue: '#7fd8ff', dark_blue: '#3d6bff', purple: '#9b5cf6', purple_pink: '#d65db1',
    light_pink: '#ffb3c7', red_pink: '#ff4f81', red: '#ff3030',
  };
  const TILES = {
    lights: ['Lights', '#f4f3f0', '#1f3a6e', 'M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0 0 12 3z'],
    stop: ['Stop', '#c8102e', '#fff', 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM5.6 18.4L18.4 5.6'],
    house: ['House', '#f07f7a', '#fff', 'M4 11l8-7 8 7v9H4zM10 14h4v4h-4z'],
    tree: ['Tree', '#9bcb3c', '#fff', 'M12 21v-8M8 13l4-3M12 3a5 5 0 0 0-4.8 6.4A4 4 0 0 0 9 17h6a4 4 0 0 0 1.8-7.6A5 5 0 0 0 12 3z'],
    star: ['Star', '#8467f2', '#fff', 'M12 3l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 16.8 6.6 19.7l1.1-6.1L3.2 9.4l6.1-.8z'],
    clock: ['Clock', '#e8573a', '#fff', 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM12 7v5h4'],
    wrench: ['Wrench', '#f6b21b', '#fff', 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3.5 17.5l3 3 5.8-5.8a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.5-.5-.5-2.5z'],
    lightning: ['Lightning', '#2f9a4f', '#fff', 'M13 2L4 14h7l-1 8 9-12h-7z'],
    water: ['Water', '#1e86e0', '#fff', 'M12 3c3.5 4.5 6 7.7 6 11a6 6 0 0 1-12 0c0-3.3 2.5-6.5 6-11z'],
    unknown: ['Unknown', '#5b616b', '#fff', 'M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17.5v.5'],
  };

  // Finds this device's entities by domain, translation key and device class.
  function findEntities(hass, deviceId) {
    const found = {};
    for (const entry of Object.values(hass.entities || {})) {
      if (entry.device_id !== deviceId || entry.platform !== DOMAIN) continue;
      const id = entry.entity_id;
      const domain = id.split('.')[0];
      const cls = hass.states[id]?.attributes?.device_class;
      const key = entry.translation_key;
      if (domain === 'number') found[key === 'volume' ? 'volume' : 'speed'] = id;
      else if (domain === 'select') found[{ star_tile: 'starTile', colour: 'trainColour' }[key] || 'light'] = id;
      else if (domain === 'event') found.tile = id;
      else if (domain === 'switch') found.control = id;
      else if (domain === 'button' && key) found[key] = id;
      else if (domain === 'binary_sensor') found[cls === 'battery' ? 'batteryLow' : 'connected'] = id;
      else if (domain === 'sensor') {
        if (cls === 'battery') found.battery = id;
        else if (cls === 'voltage') found.voltage = id;
        else if (key === 'last_tile') found.lastTile = id;
        else if (key === 'motor') found.motor = id;
        else if (key === 'measured_speed') found.measured = id;
      }
    }
    return found;
  }

  function trainDevices(hass) {
    const ids = new Set(Object.values(hass.entities || {})
      .filter((e) => e.platform === DOMAIN && e.device_id).map((e) => e.device_id));
    return [...ids];
  }

  // What the purple tile can play, in the order of the DUPLO app: key, name, icon (stroked, 24×24).
  const STAR_SOUNDS = [
    ['default', 'Default', 'M12 3l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 16.8 6.6 19.7l1.1-6.1L3.2 9.4l6.1-.8z'],
    ['beach', 'Beach', 'M3 15c3.5-1 4-9 10.5-9.5 3-.2 5 1.6 5.2 3.6-1.8-1.2-4-.6-4.5 1.2-.5 2 1.4 3.4 3.3 3M3 19c1.5 0 2-1 3.5-1s2 1 3.5 1 2-1 3.5-1 2 1 3.5 1 2-1 3.5-1'],
    ['cafe', 'Café', 'M5 9h11v4a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10.5h1.5a2.5 2.5 0 0 1 0 5H16M9 3.5v2.5M12 3.5v2.5'],
    ['lullaby', 'Lullaby', 'M15 4a8 8 0 1 0 5 12A7 7 0 0 1 15 4z'],
    ['birthday', 'Birthday', 'M4 13h16v7H4zM4 16.5c2 1.5 4-1.5 6 0s4-1.5 6 0 3 0 4-.5M12 13V9.5M12 7a1.2 1.2 0 0 0 0-3'],
    ['weather_change', 'Weather change', 'M7 15a4 4 0 0 1 .5-8 5 5 0 0 1 9.6 1.5A3.3 3.3 0 0 1 17 15zM9 18l-1 2.5M13 18l-1 2.5M17 18l-1 2.5'],
    ['custom_sound', 'My sound', 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v4'],
  ];
  // Sending a sound to the train from Home Assistant is turned off: a failed send
  // left a train unusable until the LEGO app repaired it. See SOUND_UPLOAD_ENABLED
  // in const.py for what was found and what's needed first. Until then, custom
  // sounds are uploaded with the LEGO DUPLO app, and the sound library is hidden.
  const SOUND_UPLOAD = false;
  const STEP = 5;          // throttle and step-button increment, %
  // The lever's dead zone: the first DEAD_ZONE % of its travel either side of the centre
  // means stop, so a brush of the lever doesn't jerk a stopped train. Beyond it the rest of
  // the travel covers the speeds from 5 % up, and the lever springs back to the centre when
  // let go inside the zone.
  const DEAD_ZONE = 10;
  const toSpeed = (pos) => Math.abs(pos) <= DEAD_ZONE ? 0
    : Math.sign(pos) * Math.max(STEP, Math.round((Math.abs(pos) - DEAD_ZONE) * 100 / (100 - DEAD_ZONE) / STEP) * STEP);
  const toLever = (speed) => speed === 0 ? 0
    : Math.sign(speed) * Math.round(Math.abs(speed) * (100 - DEAD_ZONE) / 100 + DEAD_ZONE);
  const SEND_MS = 200;     // at most one speed command per this while dragging
  const HOLD_MS = 1500;    // ignore the train's reports this long after a local change
  const HISTORY_DAYS = 7;  // how far back to look for earlier tiles

  const num = (hass, id) => {
    const v = parseFloat(hass.states[id]?.state);
    return Number.isFinite(v) ? v : null;
  };

  // The train's colour, from its Train colour setting: roof and number plate (top, bottom, text,
  // highlight, shadow) and a faint wash over the top of the card. "none" is plain grey.
  const TINTS = {
    none: ['#a3aab4', '#7f8792', '#c9ced5', '#a0a7b1', '#22262c', '#e4e7eb', '#737a84', 'rgba(0,0,0,0)'],
    yellow: ['#ffd84a', '#f2bd17', '#d9b56a', '#b88f3e', '#3a2a0c', '#f3dca4', '#8c6a2a', 'rgba(255,210,31,.12)'],
    green: ['#5ce383', '#2fb556', '#6cd68a', '#35a457', '#0c2a15', '#b2f0c3', '#22753b', 'rgba(61,220,99,.11)'],
    red: ['#ff6a5e', '#de3326', '#f06a5f', '#c43a2d', '#ffffff', '#ffaba3', '#8f251c', 'rgba(255,72,56,.12)'],
    blue: ['#5d9bff', '#2c66dc', '#6a9ef2', '#3468c8', '#ffffff', '#b3cdfa', '#244a92', 'rgba(70,130,255,.13)'],
    orange: ['#ffad55', '#f08219', '#f5ac62', '#d2802f', '#2e1604', '#fbd4ab', '#94561c', 'rgba(255,150,50,.12)'],
    purple: ['#b18bff', '#7f52e6', '#ac8cf2', '#7756d0', '#ffffff', '#d8c8fb', '#533a99', 'rgba(150,100,255,.13)'],
    pink: ['#ffa6c9', '#f06d9f', '#f6a7c6', '#d76b93', '#3a0d1e', '#fbd2e2', '#9c4566', 'rgba(255,120,170,.12)'],
  };
  const TINT_STYLE = Object.entries(TINTS).map(([name, [ra, rb, pa, pb, ink, hi, lo, wash]]) =>
    `ha-card[data-tint="${name}"] { --roof-a: ${ra}; --roof-b: ${rb}; --plate-a: ${pa}; --plate-b: ${pb};
      --plate-ink: ${ink}; --plate-hi: ${hi}; --plate-lo: ${lo}; --wash: ${wash}; }`).join('\n');

  const STYLE = `
    ${TINT_STYLE}
    :host { display: block; }
    ha-card { overflow: hidden; background: linear-gradient(var(--wash), rgba(0,0,0,0) 320px), #1b2027;
      color: #e9e6df; border-radius: 18px;
      font-family: var(--ha-font-family-body, Inter, system-ui, sans-serif); }
    .roof { background: linear-gradient(var(--roof-a), var(--roof-b)); height: 14px; }
    .head { display: flex; align-items: center; gap: 12px; padding: 14px 18px 10px; }
    .plate { flex: 1; min-width: 0; background: linear-gradient(var(--plate-a), var(--plate-b)); color: var(--plate-ink);
      border-radius: 8px; padding: 6px 12px; font-weight: 700; letter-spacing: .5px;
      box-shadow: inset 0 1px 0 var(--plate-hi), inset 0 -2px 0 var(--plate-lo);
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .lamps { display: flex; gap: 10px; align-items: center; font-size: 11px; color: #a9b0ba; }
    .lamp { display: flex; flex-direction: column; align-items: center; gap: 3px; width: 44px; }
    .led { width: 14px; height: 14px; border-radius: 50%; background: #3a3f47;
      box-shadow: inset 0 -2px 3px rgba(0,0,0,.5); }
    .led.on.green { background: #3ddc63; box-shadow: 0 0 10px #3ddc63; }
    .led.on.amber { background: #ffb020; box-shadow: 0 0 10px #ffb020; }
    .led.on.red { background: #ff3b30; box-shadow: 0 0 10px #ff3b30; }
    .led.blink { animation: blink 1s steps(2, start) infinite; }
    @keyframes blink { to { visibility: hidden; } }
    .console { display: grid; grid-template-columns: minmax(0, 1fr) 128px; gap: 14px; padding: 4px 18px 14px; }
    .left { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
    .dial { background: radial-gradient(circle at 50% 70%, #2b323c, #15191f); border-radius: 14px;
      padding: 8px 8px 4px; box-shadow: inset 0 2px 8px rgba(0,0,0,.6);
      display: flex; flex-direction: column; justify-content: center; flex: 1; }
    .dial svg { width: 100%; height: auto; display: block; }
    .readout { display: flex; justify-content: center; gap: 14px; flex-wrap: wrap; padding-bottom: 6px;
      font: 600 13px/1.3 ui-monospace, Menlo, Consolas, monospace; color: #9fe6b0; }
    .readout span { white-space: nowrap; }
    .throttle { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px;
      background: #14181d; border-radius: 14px; padding: 10px 0; box-shadow: inset 0 2px 8px rgba(0,0,0,.6); }
    .step { width: 100px; height: 60px; border-radius: 16px; font-size: 26px; font-weight: 800; line-height: 1;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; }
    .step small { font-size: 10px; letter-spacing: 1px; }
    .step.up { background: linear-gradient(#3ddc63, #23964a); color: #062b12; box-shadow: 0 3px 0 #145c2c; }
    .step.down { background: linear-gradient(#ff9a6c, #d8612f); color: #3a1300; box-shadow: 0 3px 0 #7d3514; }
    .step:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 1px 0 rgba(0,0,0,.6); }
    .slot { position: relative; height: 272px; width: 84px; display: flex; justify-content: center; }
    .slot::before { content: ''; position: absolute; top: 6px; bottom: 6px; left: 50%; width: 12px;
      margin-left: -6px; border-radius: 5px; background: #07090b; box-shadow: inset 0 1px 3px #000; }
    .slot::after { content: ''; position: absolute; left: 4px; right: 4px; top: 50%; height: 2px; background: #59606b; }
    input.lever { -webkit-appearance: none; appearance: none; writing-mode: vertical-lr; direction: rtl;
      width: 84px; height: 272px; margin: 0; background: transparent; position: relative; z-index: 1; cursor: grab;
      touch-action: none; }
    input.lever::-webkit-slider-runnable-track { background: transparent; width: 84px; }
    input.lever::-moz-range-track { background: transparent; }
    /* Throttle handle: a steel grip with ridges and a yellow index line, shaded like a cylinder. */
    input.lever::-webkit-slider-thumb { -webkit-appearance: none; width: 84px; height: 60px; border-radius: 16px;
      border: 2px solid #101317; box-sizing: border-box; background: var(--grip);
      box-shadow: 0 5px 0 #0b0d10, 0 8px 14px rgba(0,0,0,.7), inset 0 2px 0 rgba(255,255,255,.55); }
    input.lever::-moz-range-thumb { width: 84px; height: 60px; border-radius: 16px; border: 2px solid #101317;
      box-sizing: border-box; background: var(--grip); box-shadow: 0 5px 0 #0b0d10, 0 8px 14px rgba(0,0,0,.7); }
    input.lever {
      --grip:
        linear-gradient(to bottom, transparent 44%, #111 44%, #111 46%, #ffd21f 46%, #ffd21f 54%, #111 54%, #111 56%, transparent 56%),
        repeating-linear-gradient(to bottom, rgba(255,255,255,.35) 0 2px, rgba(0,0,0,.28) 2px 6px),
        linear-gradient(to right, #2c3138 0%, #7d8792 14%, #dfe4ea 38%, #f7f9fb 48%, #b4bcc6 64%, #59626d 86%, #23272d 100%);
    }
    input.lever:active { cursor: grabbing; }
    input.lever:disabled { cursor: not-allowed; }
    input.lever:disabled { --grip:
        linear-gradient(to bottom, transparent 46%, #6b5a1c 46%, #6b5a1c 54%, transparent 54%),
        repeating-linear-gradient(to bottom, rgba(255,255,255,.12) 0 2px, rgba(0,0,0,.25) 2px 6px),
        linear-gradient(to right, #262a30, #4d545d 45%, #2a2e34); }
    .buttons { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; padding: 0 18px 14px; }
    button { font: inherit; border: 0; cursor: pointer; -webkit-tap-highlight-color: transparent; }
    button:disabled { cursor: not-allowed; opacity: .45; }
    .big { height: 64px; border-radius: 32px; font-weight: 800; font-size: 17px; letter-spacing: 1px;
      display: flex; align-items: center; justify-content: center; gap: 8px; }
    .big svg { width: 24px; height: 24px; flex: none; }
    .stop { background: radial-gradient(circle at 50% 35%, #ff5a4f, #b3140c); color: #fff;
      box-shadow: 0 4px 0 #6d0b06, 0 6px 12px rgba(0,0,0,.5); }
    .horn { background: radial-gradient(circle at 50% 35%, #ffe066, #d9a400); color: #3a2a00;
      box-shadow: 0 4px 0 #8a6800, 0 6px 12px rgba(0,0,0,.5); }
    .big:active:not(:disabled) { transform: translateY(3px); box-shadow: 0 1px 0 rgba(0,0,0,.6); }
    .section { padding: 0 18px 14px; }
    .title { font-size: 11px; font-weight: 700; letter-spacing: 1px; color: #a9b0ba; margin-bottom: 8px; }
    .colours-wrap { container-type: inline-size; }
    .colours { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 8px; justify-items: center; }
    @container (min-width: 470px) { .colours { grid-template-columns: repeat(11, minmax(0, 1fr)); gap: 6px; } }
    .colour { width: 100%; max-width: 52px; aspect-ratio: 1; padding: 0; border-radius: 50%; border: 3px solid #2b313a; background: var(--c);
      box-shadow: inset 0 -4px 6px rgba(0,0,0,.35); }
    .colour.selected { border-color: #ffd84a; box-shadow: 0 0 12px var(--c), inset 0 -4px 6px rgba(0,0,0,.35); }
    .colour.off { background: repeating-linear-gradient(45deg, #3a3f47 0 6px, #2b3038 6px 12px); }
    .info { display: grid; grid-template-columns: minmax(186px, 1fr) minmax(0, 1fr); gap: 12px; padding: 0 18px 14px; }
    .panel { background: #14181d; border-radius: 14px; padding: 12px; box-sizing: border-box;
      box-shadow: inset 0 2px 8px rgba(0,0,0,.6); }
    .battery { display: flex; flex-direction: column; gap: 10px; }
    .cell { height: 30px; margin-right: 6px; border: 2px solid #59606b; border-radius: 5px; padding: 2px; position: relative; }
    .cell::after { content: ''; position: absolute; right: -8px; top: 8px; width: 5px; height: 12px;
      background: #59606b; border-radius: 0 2px 2px 0; }
    .charge { height: 100%; border-radius: 2px; background: #3ddc63; width: 0; }
    .big-number { font: 700 24px/1 ui-monospace, Menlo, Consolas, monospace; }
    .sub { font-size: 12px; color: #a9b0ba; margin-top: 8px; }
    .tiles-panel { container-type: inline-size; }
    .tiles { display: flex; align-items: center; justify-content: center; gap: 8px; }
    @container (max-width: 154px) { .history .pill:first-child { display: none; } }
    .history { display: flex; justify-content: flex-end; align-items: center; gap: 5px; min-width: 0; overflow: hidden; }
    .pill { width: 22px; height: 50px; border-radius: 10px; display: flex; align-items: flex-end;
      justify-content: center; padding-bottom: 6px; box-sizing: border-box; flex: none; background: #2b313a; }
    .pill svg { width: 14px; height: 14px; fill: none; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
    .history .pill { opacity: .8; }
    .history .pill.empty { opacity: .35; }
    .pill.latest { width: 40px; height: 80px; border-radius: 16px; padding-bottom: 10px;
      box-shadow: 0 0 0 3px #ffd84a, 0 0 16px rgba(255,216,74,.45); margin: 3px 3px 3px 4px; }
    .pill.latest svg { width: 24px; height: 24px; }
    .latest-info { text-align: center; margin-top: 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .tile-name { font-weight: 800; font-size: 16px; }
    .tile-when { display: inline; margin: 0; }
    .foot { display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 10px 18px 16px; border-top: 1px solid #2b313a; font-size: 13px; color: #c9ced6; }
    .foot-wrap { container-type: inline-size; border-top: 1px solid #2b313a; }
    .foot-wrap .foot { border-top: 0; }
    .foot-label { min-width: 0; }
    .foot-actions { display: flex; align-items: center; gap: 10px; flex: none; }
    .reconnect { width: 132px; height: 36px; border-radius: 18px; padding: 0 10px; background: #2b313a; color: #e9e6df;
      font-weight: 800; font-size: 12px; letter-spacing: .5px; display: flex; align-items: center; justify-content: center;
      gap: 6px; white-space: nowrap; box-shadow: 0 2px 0 #0b0d10; }
    .reconnect[hidden] { display: none; }
    .reconnect svg { width: 18px; height: 18px; flex: none; }
    .reconnect.busy svg { animation: spin 1s linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
    .reconnect:active:not(:disabled) { transform: translateY(1px); }
    @container (max-width: 400px) { .reconnect { width: 36px; padding: 0; } .reconnect span { display: none; } }
    .switch { width: 64px; height: 36px; border-radius: 18px; background: #3a3f47; position: relative; flex: none; }
    .switch::after { content: ''; position: absolute; top: 4px; left: 4px; width: 28px; height: 28px; border-radius: 50%;
      background: #d9dde3; transition: left .15s; }
    .switch.on { background: #2f9a4f; } .switch.on::after { left: 32px; }
    .settings { margin: 0 18px 14px; }
    .setting-name { font-weight: 700; font-size: 14px; margin: 4px 0 8px; }
    .volume-row { display: grid; grid-template-columns: 40px minmax(0, 1fr) 40px 52px; align-items: center; gap: 8px; }
    .vol-step { width: 40px; height: 40px; border-radius: 12px; background: #2b313a; color: #e9e6df;
      font-size: 22px; font-weight: 800; line-height: 1; padding: 0; box-shadow: 0 3px 0 #0b0d10; }
    .vol-step:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 1px 0 #0b0d10; }
    input.volume { width: 100%; height: 32px; margin: 0; accent-color: #ffd84a; }
    .vol-value { font: 700 16px/1 ui-monospace, Menlo, Consolas, monospace; text-align: right; }
    .settings .sub:empty { display: none; }
    .group { margin-top: 14px; padding-top: 12px; border-top: 1px solid #2b313a; }
    .setting-row { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; min-width: 0; }
    .setting-row .setting-name { flex: none; }
    .setting-hint { font-size: 12px; color: #a9b0ba; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .star-wrap { container-type: inline-size; }
    .star-sounds { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
    @container (max-width: 330px) { .star-sounds { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    .chip { height: 40px; border-radius: 12px; padding: 0 4px; background: #2b313a; color: #e9e6df; font-weight: 700;
      font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; box-shadow: 0 3px 0 #0b0d10; }
    .chip[aria-pressed="true"] { background: #8467f2; color: #fff; box-shadow: 0 3px 0 #4a36a8; }
    .chip:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 1px 0 #0b0d10; }
    .sound-list { display: flex; flex-direction: column; gap: 6px; height: 236px; overflow-y: auto; padding-right: 2px;
      overscroll-behavior: contain; }
    .sound { display: grid; grid-template-columns: 40px minmax(0, 1fr) 40px; align-items: center; gap: 10px; flex: none;
      padding: 4px; border-radius: 12px; background: #1b2027; border: 2px solid transparent; cursor: pointer; }
    .sound[aria-selected="true"] { border-color: #ffd84a; background: #232a33; }
    .sname { font-weight: 700; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .smeta { font-size: 11px; color: #a9b0ba; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .round { width: 40px; height: 40px; border-radius: 50%; padding: 0; background: #2b313a; color: #e9e6df;
      display: flex; align-items: center; justify-content: center; flex: none; }
    .round svg { width: 20px; height: 20px; }
    .round.play { background: #3ddc63; color: #062b12; }
    .round.play.playing { background: #ff9a6c; color: #3a1300; }
    .round.del { background: transparent; color: #a9b0ba; }
    .round.blank { visibility: hidden; }
    .add-row, .draft-row { display: grid; gap: 8px; margin-top: 8px; height: 44px; align-items: center; }
    .add-row { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
    .draft-row { grid-template-columns: 40px minmax(0, 1fr) 72px 40px; }
    .add-row[hidden], .draft-row[hidden] { display: none; }
    .pill-btn { height: 44px; border-radius: 22px; padding: 0 10px; background: #2b313a; color: #e9e6df; font-weight: 800;
      font-size: 13px; letter-spacing: .5px; display: flex; align-items: center; justify-content: center; gap: 6px;
      white-space: nowrap; box-shadow: 0 3px 0 #0b0d10; }
    .pill-btn svg { width: 18px; height: 18px; flex: none; }
    .pill-btn.recording { background: #ff3b30; color: #fff; }
    .pill-btn.save { background: #ffd84a; color: #3a2a00; }
    .pill-btn:active:not(:disabled), .round:active:not(:disabled) { transform: translateY(2px); }
    input.sound-name { height: 40px; min-width: 0; box-sizing: border-box; border-radius: 10px; border: 1px solid #3a3f47;
      background: #1b2027; color: #e9e6df; padding: 0 10px; font: inherit; font-size: 14px; }
    .send { width: 100%; height: 52px; margin-top: 10px; border-radius: 26px; font-weight: 800; font-size: 15px; letter-spacing: 1px;
      background: radial-gradient(circle at 50% 35%, #a58bff, #6a4fe0); color: #fff; box-shadow: 0 4px 0 #3b2a8f;
      display: flex; align-items: center; justify-content: center; gap: 8px; }
    .send svg { width: 20px; height: 20px; }
    .send:active:not(:disabled) { transform: translateY(3px); box-shadow: 0 1px 0 #3b2a8f; }
    .progress { height: 8px; margin-top: 10px; border-radius: 4px; background: #2b313a; overflow: hidden; }
    .progress > div { height: 100%; width: 0; background: #a58bff; transition: width .3s; }
    .progress.failed > div { background: #ff3b30; }
    .send-status { min-height: 32px; margin-top: 6px; font-size: 12px; line-height: 16px; color: #a9b0ba; }
    .send-status.error { color: #ff8a80; }
    .volume-line { display: grid; grid-template-columns: 22px 32px minmax(0, 1fr) 32px 46px; align-items: center; gap: 8px;
      margin: 0 18px 12px; padding: 4px 10px; height: 40px; box-sizing: border-box; border-radius: 12px; background: #14181d;
      box-shadow: inset 0 2px 6px rgba(0,0,0,.5); }
    .volume-line[hidden] { display: none; }
    .volume-line .vol-icon { width: 22px; height: 22px; color: #a9b0ba; }
    .volume-line .vol-step { width: 32px; height: 28px; border-radius: 9px; font-size: 18px; box-shadow: 0 2px 0 #0b0d10; }
    .volume-line input.volume { height: 28px; }
    .volume-line .vol-value { font-size: 14px; }
    .star-title { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
    .star-name { color: #e9e6df; letter-spacing: 0; font-weight: 700; font-size: 12px; white-space: nowrap;
      overflow: hidden; text-overflow: ellipsis; min-width: 0; }
    .star-row { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; justify-items: center; }
    .star-btn { width: 100%; max-width: 52px; aspect-ratio: 1; padding: 0; border-radius: 14px; background: #2b313a; color: #c9ced6;
      display: flex; align-items: center; justify-content: center; box-shadow: 0 3px 0 #0b0d10; }
    .star-btn svg { width: 60%; height: 60%; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
    .star-btn[aria-pressed="true"] { background: #8467f2; color: #fff; box-shadow: 0 3px 0 #4a36a8, 0 0 12px rgba(132,103,242,.5); }
    .star-btn:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 1px 0 #0b0d10; }
    .asleep { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
    .asleep .reconnect { flex: none; }
    .asleep { margin: 0 18px 14px; padding: 10px 12px; border-radius: 10px; background: #2a2f37; color: #ffd84a;
      font-size: 13px; }
    .asleep[hidden] { display: none; }
    .warn { padding: 18px; color: #ffb020; }
  `;

  const ICON_HORN = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 10v4h4l5 4V6L7 10H3zm13.5 2A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z"/></svg>';
  const svg = (d) => `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="${d}"/></svg>`;
  const ICON_PLAY = svg('M8 5v14l11-7z');
  const ICON_HALT = svg('M7 7h10v10H7z');
  const ICON_MIC = svg('M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-3.1a7 7 0 0 0 6-6.9z');
  const ICON_FILE = svg('M10 4H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-8z');
  const ICON_TRASH = svg('M6 19a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7H6zM19 4h-3.5l-1-1h-5l-1 1H5v2h14z');
  const ICON_CLOSE = svg('M19 6.4L17.6 5 12 10.6 6.4 5 5 6.4 10.6 12 5 17.6 6.4 19 12 13.4 17.6 19 19 17.6 13.4 12z');
  const ICON_SEND = svg('M2 21l21-9L2 3v7l15 2-15 2z');
  const ICON_RECONNECT = svg('M12 4V1L8 5l4 4V6a6 6 0 0 1 5.7 7.9l1.5 1.5A8 8 0 0 0 12 4zm0 14a6 6 0 0 1-5.7-7.9L4.8 8.6A8 8 0 0 0 12 20v3l4-4-4-4z');
  const ICON_STOP = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5h8l3 3v8l-3 3H8l-3-3V8z"/></svg>';

  function dial() {
    // 240° gauge from -100 (left) to +100 (right).
    const ticks = [];
    for (let v = -100; v <= 100; v += 20) {
      const a = (v / 100) * 120 * Math.PI / 180;
      const x1 = 100 + Math.sin(a) * 78, y1 = 100 - Math.cos(a) * 78;
      const x2 = 100 + Math.sin(a) * (v % 50 === 0 ? 64 : 70), y2 = 100 - Math.cos(a) * (v % 50 === 0 ? 64 : 70);
      ticks.push(`<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#c9ced6" stroke-width="${v % 50 === 0 ? 3 : 1.5}"/>`);
    }
    const arc = (from, to, colour) => {
      const p = (v) => { const a = (v / 100) * 120 * Math.PI / 180; return `${(100 + Math.sin(a) * 84).toFixed(1)} ${(100 - Math.cos(a) * 84).toFixed(1)}`; };
      return `<path d="M${p(from)} A84 84 0 ${Math.abs(to - from) > 150 ? 1 : 0} 1 ${p(to)}" stroke="${colour}" stroke-width="6" fill="none" stroke-linecap="round"/>`;
    };
    return `<svg viewBox="0 0 200 164" role="img" aria-label="Speedometer">
      ${arc(-100, -2, '#ff8a5c')}${arc(2, 100, '#3ddc63')}${ticks.join('')}
      <text x="27" y="160" fill="#ff8a5c" font-size="12" font-weight="700" text-anchor="middle">REV</text>
      <text x="173" y="160" fill="#3ddc63" font-size="12" font-weight="700" text-anchor="middle">FWD</text>
      <g class="needle"><line x1="100" y1="100" x2="100" y2="30" stroke="#ff3030" stroke-width="4" stroke-linecap="round"/></g>
      <circle cx="100" cy="100" r="9" fill="#d9b56a"/>
      <text class="value" x="100" y="130" fill="#e9e6df" font-size="20" font-weight="700" text-anchor="middle">0%</text>
      <text x="100" y="145" fill="#a9b0ba" font-size="9" font-weight="700" letter-spacing="1.5" text-anchor="middle">POWER</text>
    </svg>`;
  }

  class DuploTrainCard extends HTMLElement {
    static getConfigElement() { return document.createElement('duplo-train-card-editor'); }

    static getStubConfig(hass) {
      return { device: trainDevices(hass)[0] || '' };
    }

    setConfig(config) {
      this._config = config || {};
      this._built = false;
      if (this._hass) this._render();
    }

    set hass(hass) {
      this._hass = hass;
      this._render();
    }

    getCardSize() { return 9; }

    getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }

    _render() {
      const hass = this._hass;
      if (!hass || !this._config) return;
      if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
      const deviceId = this._config.device;
      const ents = deviceId ? findEntities(hass, deviceId) : {};
      if (!deviceId || !ents.speed) {
        this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card data-tint="none"><div class="roof"></div>
          <div class="warn">${deviceId ? 'This device has no DUPLO train entities.' : 'Choose a DUPLO train in the card settings.'}</div></ha-card>`;
        this._built = false;
        return;
      }
      if (!this._built || this._deviceId !== deviceId) this._build(ents, deviceId);
      this._update(ents);
    }

    _build(ents, deviceId) {
      this._shownSpeed = undefined;  // a new needle to draw
      this._deviceId = deviceId;
      const colours = Object.entries(LIGHTS).map(([name, c]) =>
        `<button class="colour ${name === 'off' ? 'off' : ''}" style="--c:${c}" data-colour="${name}"
          aria-label="Headlight ${name.replace('_', ' ')}" title="${name.replace('_', ' ')}"></button>`).join('');
      this.shadowRoot.innerHTML = `<style>${STYLE}</style>
        <ha-card data-tint="none">
          <div class="roof"></div>
          <div class="head">
            <div class="plate"></div>
            <div class="lamps">
              <div class="lamp"><span class="led conn"></span>Link</div>
              <div class="lamp"><span class="led batt"></span>Battery</div>
            </div>
          </div>
          <div class="volume-line" hidden>
            <span class="vol-icon">${ICON_HORN}</span>
            <button class="vol-step vol-down" aria-label="Quieter">−</button>
            <input class="volume" type="range" min="0" max="100" step="5" value="50" aria-label="Volume">
            <button class="vol-step vol-up" aria-label="Louder">+</button>
            <span class="vol-value">–</span>
          </div>
          ${SOUND_UPLOAD ? `<div class="settings panel sound-settings">
              <div>
                <div class="setting-row"><span class="setting-name">My sound</span>
                  <span class="setting-hint on-train"></span></div>
                <div class="sound-list" role="listbox" aria-label="Sounds"></div>
                <div class="add-row">
                  <button class="pill-btn rec">${ICON_MIC}<span>RECORD</span></button>
                  <button class="pill-btn file">${ICON_FILE}<span>FILE</span></button>
                </div>
                <div class="draft-row" hidden>
                  <button class="round play draft-play" aria-label="Listen to the new sound">${ICON_PLAY}</button>
                  <input class="sound-name" maxlength="40" aria-label="Name of the new sound" placeholder="Name">
                  <button class="pill-btn save">SAVE</button>
                  <button class="round draft-close" aria-label="Discard the new sound">${ICON_CLOSE}</button>
                </div>
                <input class="file-input" type="file" accept="audio/*" hidden>
                <button class="send">${ICON_SEND}SEND TO TRAIN</button>
                <div class="progress"><div></div></div>
                <div class="send-status"></div>
              </div>
          </div>` : ''}
          <div class="asleep" hidden><span class="asleep-text"></span>
            <button class="reconnect banner-reconnect" aria-label="Reconnect to the train">${ICON_RECONNECT}<span>RECONNECT</span></button></div>
          <div class="console">
            <div class="left">
              <div class="dial">${dial()}<div class="readout"></div></div>
              <button class="big horn">${ICON_HORN}HORN</button>
              <button class="big stop">${ICON_STOP}STOP</button>
            </div>
            <div class="throttle">
              <button class="step up" aria-label="Faster forward">▲<small>+5</small></button>
              <div class="slot"><input class="lever" type="range" min="-100" max="100" step="1" value="0"
                aria-label="Throttle"></div>
              <button class="step down" aria-label="Slower or reverse">▼<small>−5</small></button>
            </div>
          </div>
          <div class="section"><div class="title">HEADLIGHTS</div><div class="colours-wrap"><div class="colours">${colours}</div></div></div>
          <div class="section star-section"><div class="title star-title"><span>PURPLE TILE</span><span class="star-name"></span></div>
            <div class="star-row">${STAR_SOUNDS.map(([key, label, icon]) =>
              `<button class="star-btn" data-star="${key}" aria-pressed="false" aria-label="Purple tile: ${label}" title="${label}"><svg viewBox="0 0 24 24"><path d="${icon}"/></svg></button>`).join('')}</div></div>
          <div class="info">
            <div class="panel tiles-panel">
              <div class="title">TILES</div>
              <div class="tiles">
                <div class="history">${'<div class="pill empty"></div>'.repeat(4)}</div>
                <div class="pill latest"></div>
              </div>
              <div class="latest-info"><span class="tile-name">–</span> <span class="sub tile-when"></span></div>
            </div>
            <div class="panel">
              <div class="title">BATTERY</div>
              <div class="battery"><div class="big-number pct">–</div><div class="cell"><div class="charge"></div></div></div>
              <div class="sub volts"></div>
            </div>
          </div>
          <div class="foot-wrap"><div class="foot"><span class="foot-label">Home Assistant control</span>
            <div class="foot-actions">
              <button class="reconnect" aria-label="Reconnect to the train" title="Drop the connection and connect again">${ICON_RECONNECT}<span>RECONNECT</span></button>
              <button class="switch" role="switch" aria-label="Home Assistant control"></button>
            </div></div></div>
        </ha-card>`;
      const $ = (s) => this.shadowRoot.querySelector(s);
      this._el = {
        card: $('ha-card'), plate: $('.plate'), conn: $('.led.conn'), batt: $('.led.batt'), asleep: $('.asleep'),
        needle: $('.needle'), value: $('.dial .value'), readout: $('.readout'), lever: $('.lever'),
        stop: $('.stop'), horn: $('.horn'), colours: [...this.shadowRoot.querySelectorAll('.colour')],
        charge: $('.charge'), pct: $('.pct'), volts: $('.volts'), pill: $('.pill.latest'),
        history: [...this.shadowRoot.querySelectorAll('.history .pill')], up: $('.step.up'), down: $('.step.down'),
        tileName: $('.tile-name'), tileWhen: $('.tile-when'), sw: $('.switch'), reconnect: $('.reconnect'),
        volumeLine: $('.volume-line'), volume: $('.volume'), volValue: $('.vol-value'),
        volDown: $('.vol-down'), volUp: $('.vol-up'), asleepText: $('.asleep-text'),
        starSection: $('.star-section'), starName: $('.star-name'),
        chips: [...this.shadowRoot.querySelectorAll('.star-btn')],
        reconnectButtons: [...this.shadowRoot.querySelectorAll('.reconnect')],
        onTrain: $('.on-train'), soundList: $('.sound-list'), addRow: $('.add-row'), rec: $('.rec'),
        file: $('.file'), fileInput: $('.file-input'), draftRow: $('.draft-row'), draftPlay: $('.draft-play'),
        draftName: $('.sound-name'), save: $('.save'), draftClose: $('.draft-close'), send: $('.send'),
        progress: $('.progress'), bar: $('.progress > div'), status: $('.send-status'),
      };
      const call = (domain, service, data) => this._hass.callService(domain, service, data);
      const e = () => findEntities(this._hass, this._deviceId);
      const lever = this._el.lever;
      // Sends the speed while the lever moves: at once, then at most every SEND_MS,
      // always ending with the latest value.
      this._pending = null;
      this._timer = null;
      const send = (v) => {
        this._holdUntil = Date.now() + HOLD_MS;
        this._pending = v;
        if (this._timer) return;
        const fire = () => {
          if (this._pending === null) { this._timer = null; return; }
          const value = this._pending;
          this._pending = null;
          call('number', 'set_value', { entity_id: e().speed, value });
          this._timer = setTimeout(fire, SEND_MS);
        };
        fire();
      };
      // The speed the train was last given, or reported when the lever isn't in use.
      this._sent = null;
      const setSpeed = (speed) => {
        speed = Math.max(-100, Math.min(100, Math.round(speed / STEP) * STEP));
        this._showSpeed(speed);
        if (speed !== this._sent) { this._sent = speed; send(speed); }
        else this._holdUntil = Date.now() + HOLD_MS;
        return speed;
      };
      // While dragging the lever stays under the finger; let go, it sits on the speed it set.
      lever.addEventListener('pointerdown', () => { this._dragging = true; });
      for (const end of ['pointerup', 'pointercancel']) lever.addEventListener(end, () => { this._dragging = false; });
      lever.addEventListener('input', () => setSpeed(toSpeed(Number(lever.value))));
      lever.addEventListener('change', () => {
        this._dragging = false;
        lever.value = String(toLever(setSpeed(toSpeed(Number(lever.value)))));
      });
      const current = () => this._sent ?? toSpeed(Number(lever.value));
      const step = (delta) => { lever.value = String(toLever(setSpeed(current() + delta))); };
      this._el.up.addEventListener('click', () => step(STEP));
      this._el.down.addEventListener('click', () => step(-STEP));
      this._el.stop.addEventListener('click', () => {
        this._pending = null;
        this._holdUntil = Date.now() + HOLD_MS;
        lever.value = 0;
        this._sent = 0;
        this._showSpeed(0);
        call('button', 'press', { entity_id: e().stop });
      });
      this._el.horn.addEventListener('click', () => call('button', 'press', { entity_id: e().horn }));
      for (const b of this._el.colours) {
        b.addEventListener('click', () => call('select', 'select_option', { entity_id: e().light, option: b.dataset.colour }));
      }
      this._el.sw.addEventListener('click', () => call('switch', 'toggle', { entity_id: e().control }));
      // Reconnect: the label stays; the icon spins until the train answers or the attempt fails.
      const reconnect = async () => {
        if (this._reconnecting) return;
        this._reconnecting = true;
        this._reconnectError = null;
        this._update(e());
        try {
          await call('button', 'press', { entity_id: e().reconnect });
        } catch (err) {
          this._reconnectError = err?.message || String(err);
        }
        this._reconnecting = false;
        this._update(e());
      };
      for (const b of this._el.reconnectButtons) b.addEventListener('click', reconnect);
      // Volume: sent when the slider is let go or a step button is pressed.
      const vol = this._el.volume;
      const setVolume = (v) => {
        v = Math.max(0, Math.min(100, Math.round(v / STEP) * STEP));
        vol.value = String(v);
        this._el.volValue.textContent = `${v}%`;
        this._volHoldUntil = Date.now() + HOLD_MS;
        call('number', 'set_value', { entity_id: e().volume, value: v });
      };
      vol.addEventListener('pointerdown', () => { this._volDragging = true; });
      for (const end of ['pointerup', 'pointercancel']) vol.addEventListener(end, () => { this._volDragging = false; });
      vol.addEventListener('input', () => { this._el.volValue.textContent = `${vol.value}%`; });
      vol.addEventListener('change', () => { this._volDragging = false; setVolume(Number(vol.value)); });
      this._el.volDown.addEventListener('click', () => setVolume(Number(vol.value) - STEP));
      this._el.volUp.addEventListener('click', () => setVolume(Number(vol.value) + STEP));
      for (const b of this._el.chips) {
        b.addEventListener('click', () => call('select', 'select_option', { entity_id: e().starTile, option: b.dataset.star }));
      }
      if (SOUND_UPLOAD) this._setupSounds();
      this._built = true;
      this._tileLog = new Map();
      this._loadTileHistory(ents.tile);
    }

    // The tile event entity's history gives the earlier tiles; live events are added in _update.
    async _loadTileHistory(entityId) {
      if (!entityId || !this._hass.callWS) return;
      try {
        const result = await this._hass.callWS({
          type: 'history/history_during_period', entity_ids: [entityId],
          start_time: new Date(Date.now() - HISTORY_DAYS * 86400000).toISOString(),
          minimal_response: false, no_attributes: false, significant_changes_only: false,
        });
        for (const row of result?.[entityId] || []) this._logTile(row.a?.event_type, row.s);
        this._renderTiles();
      } catch (err) {
        // History is optional: without it the card shows tiles from now on.
      }
    }

    _logTile(type, when) {
      const at = Date.parse(when);
      if (type && Number.isFinite(at)) this._tileLog.set(at, type);
    }

    _renderTiles() {
      const el = this._el;
      const recent = [...this._tileLog.entries()].sort((a, b) => a[0] - b[0]).slice(-5);
      const latest = recent.pop();
      const icon = (type) => {
        const [, , ink, path] = TILES[type] || TILES.unknown;
        return `<svg viewBox="0 0 24 24" stroke="${ink}"><path d="${path}"/></svg>`;
      };
      const older = Array(4 - recent.length).fill(null).concat(recent);
      older.forEach((item, i) => {
        const pill = el.history[i];
        pill.className = `pill${item ? '' : ' empty'}`;
        pill.style.background = item ? (TILES[item[1]] || TILES.unknown)[1] : '';
        pill.innerHTML = item ? icon(item[1]) : '';
        pill.title = item ? `${(TILES[item[1]] || TILES.unknown)[0]} · ${ago(item[0])}` : '';
      });
      if (!latest) {
        el.tileName.textContent = 'None yet';
        el.pill.style.background = '#2b313a';
        el.pill.innerHTML = '';
        el.tileWhen.textContent = '';
        return;
      }
      el.tileName.textContent = (TILES[latest[1]] || TILES.unknown)[0];
      el.pill.style.background = (TILES[latest[1]] || TILES.unknown)[1];
      el.pill.innerHTML = icon(latest[1]);
      el.tileWhen.textContent = ago(latest[0]);
    }

    // Sound library ------------------------------------------------------

    _setupSounds() {
      const el = this._el;
      this._sounds = [];
      this._wavUrls = new Map();
      this._draft = null;
      this._message = null;
      el.soundList.addEventListener('click', (ev) => {
        const row = ev.target.closest('.sound');
        if (!row) return;
        const id = row.dataset.id;
        if (ev.target.closest('.play')) this._preview(id);
        else if (ev.target.closest('.del')) this._deleteSound(id);
        else { this._selected = id; this._renderSounds(); this._updateSend(); }
      });
      el.rec.addEventListener('click', () => (this._recorder ? this._stopRecording() : this._record()));
      el.file.addEventListener('click', () => el.fileInput.click());
      el.fileInput.addEventListener('change', async () => {
        const file = el.fileInput.files?.[0];
        el.fileInput.value = '';
        if (!file) return;
        await this._makeDraft(await file.arrayBuffer(), file.name.replace(/\.[^.]+$/, ''));
      });
      el.draftPlay.addEventListener('click', () => this._preview('draft'));
      el.draftClose.addEventListener('click', () => this._closeDraft());
      el.save.addEventListener('click', () => this._saveDraft());
      el.draftName.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') this._saveDraft(); });
      el.send.addEventListener('click', () => this._sendSound());
      this._loadSounds();
    }

    async _loadSounds(select) {
      if (!this._hass.callWS) return;
      try {
        const result = await this._hass.callWS({ type: `${DOMAIN}/sounds` });
        this._sounds = result.sounds || [];
        this._sampleRate = result.sample_rate;
        this._maxSamples = result.max_samples;
      } catch (err) {
        this._sounds = [];
        this._say(`Couldn't load the sounds: ${err.message || err}`, true);
      }
      if (select) this._selected = select;
      if (!this._sounds.some((s) => s.id === this._selected)) this._selected = this._sounds[0]?.id;
      this._renderSounds();
      this._updateSend();
    }

    _renderSounds() {
      const list = this._el.soundList;
      const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
      list.innerHTML = this._sounds.map((s) => `
        <div class="sound" role="option" data-id="${esc(s.id)}" aria-selected="${s.id === this._selected}">
          <button class="round play${this._playing === s.id ? ' playing' : ''}" aria-label="Listen to ${esc(s.name)}">${this._playing === s.id ? ICON_HALT : ICON_PLAY}</button>
          <div><div class="sname">${esc(s.name)}</div>
            <div class="smeta">${s.seconds ? `${s.seconds} s · ` : ''}${s.builtin ? 'Built in' : 'Yours'}</div></div>
          <button class="round del${s.builtin ? ' blank' : ''}" aria-label="Delete ${esc(s.name)}"${s.builtin ? ' tabindex="-1" aria-hidden="true"' : ''}>${ICON_TRASH}</button>
        </div>`).join('') || '<div class="smeta">No sounds yet.</div>';
    }

    async _preview(id) {
      if (this._audio) {
        this._audio.pause();
        const was = this._playing;
        this._stopPreview();
        if (was === id) return;
      }
      let url;
      try {
        if (id === 'draft') url = this._draft?.url;
        else {
          url = this._wavUrls.get(id);
          if (!url) {
            const { wav } = await this._hass.callWS({ type: `${DOMAIN}/sounds/get`, sound_id: id });
            url = URL.createObjectURL(new Blob([Uint8Array.from(atob(wav), (c) => c.charCodeAt(0))], { type: 'audio/wav' }));
            this._wavUrls.set(id, url);
          }
        }
      } catch (err) {
        this._say(`Couldn't play the sound: ${err.message || err}`, true);
        return;
      }
      if (!url) return;
      this._audio = new Audio(url);
      this._playing = id;
      this._audio.addEventListener('ended', () => this._stopPreview());
      this._audio.play().catch(() => this._stopPreview());
      this._showPlaying();
    }

    _stopPreview() {
      this._audio = null;
      this._playing = null;
      this._showPlaying();
    }

    _showPlaying() {
      const mark = (b, on) => { b.classList.toggle('playing', on); b.innerHTML = on ? ICON_HALT : ICON_PLAY; };
      for (const row of this._el.soundList.querySelectorAll('.sound')) mark(row.querySelector('.play'), this._playing === row.dataset.id);
      mark(this._el.draftPlay, this._playing === 'draft');
    }

    async _deleteSound(id) {
      const s = this._sounds.find((x) => x.id === id);
      if (!s || s.builtin || !window.confirm(`Delete "${s.name}"?`)) return;
      try {
        await this._hass.callWS({ type: `${DOMAIN}/sounds/delete`, sound_id: id });
      } catch (err) {
        this._say(`Couldn't delete it: ${err.message || err}`, true);
      }
      await this._loadSounds();
    }

    async _record() {
      const el = this._el;
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        this._say("This browser can't record here. Recording needs the HTTPS address and microphone access.", true);
        return;
      }
      let stream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch (err) {
        this._say('Allow the microphone to record a sound.', true);
        return;
      }
      const chunks = [];
      const recorder = new MediaRecorder(stream);
      this._recorder = recorder;
      recorder.addEventListener('dataavailable', (ev) => { if (ev.data.size) chunks.push(ev.data); });
      recorder.addEventListener('stop', async () => {
        stream.getTracks().forEach((t) => t.stop());
        clearInterval(this._recTimer);
        this._recorder = null;
        el.rec.classList.remove('recording');
        el.rec.innerHTML = `${ICON_MIC}<span>RECORD</span>`;
        const blob = new Blob(chunks, { type: recorder.mimeType });
        await this._makeDraft(await blob.arrayBuffer(), 'My recording');
      });
      const seconds = Math.floor((this._maxSamples || 110208) / (this._sampleRate || 22050));
      let left = seconds;
      const show = () => { el.rec.innerHTML = `${ICON_HALT}<span>STOP ${left}</span>`; };
      el.rec.classList.add('recording');
      show();
      this._say('Recording… make your sound now.');
      recorder.start();
      this._recTimer = setInterval(() => {
        left -= 1;
        if (left <= 0) this._stopRecording(); else show();
      }, 1000);
    }

    _stopRecording() {
      clearInterval(this._recTimer);
      if (this._recorder?.state === 'recording') this._recorder.stop();
    }

    // Turns any audio the browser can decode into what the train plays:
    // mono, 22,050 Hz, unsigned 8-bit, quiet ends trimmed, at most 5 s, as loud as it goes.
    async _makeDraft(buffer, name) {
      const rate = this._sampleRate || 22050, max = this._maxSamples || 110208;
      let samples;
      try {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        const ctx = new Ctx();
        const decoded = await ctx.decodeAudioData(buffer.slice(0));
        ctx.close?.();
        const off = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * rate)), rate);
        const src = off.createBufferSource();
        src.buffer = decoded;
        src.connect(off.destination);
        src.start();
        samples = (await off.startRendering()).getChannelData(0);
      } catch (err) {
        this._say("Couldn't read that sound. Try an MP3, WAV or M4A file.", true);
        return;
      }
      let peak = 0;
      for (const v of samples) peak = Math.max(peak, Math.abs(v));
      if (peak < 0.003) { this._say('That sound is silent.', true); return; }
      const loud = Math.max(peak * 0.04, 0.003);
      let start = samples.findIndex((v) => Math.abs(v) > loud);
      let end = samples.length;
      while (end > start && Math.abs(samples[end - 1]) <= loud) end -= 1;
      start = Math.max(0, start - Math.round(rate * 0.03));
      end = Math.min(samples.length, end + Math.round(rate * 0.05), start + max);
      const cut = samples.slice(start, end);
      const fade = Math.min(Math.round(rate * 0.04), cut.length);
      for (let i = 0; i < fade; i += 1) cut[cut.length - 1 - i] *= i / fade;
      let top = 0;
      for (const v of cut) top = Math.max(top, Math.abs(v));
      const gain = Math.min(0.98 / (top || 1), 30);
      const u8 = new Uint8Array(cut.length);
      for (let i = 0; i < cut.length; i += 1) {
        const v = Math.tanh(1.5 * cut[i] * gain) / Math.tanh(1.5);
        u8[i] = Math.max(0, Math.min(255, Math.round(128 + v * 127)));
      }
      if (this._draft?.url) URL.revokeObjectURL(this._draft.url);
      this._draft = { audio: u8, url: URL.createObjectURL(new Blob([wavFile(u8, rate)], { type: 'audio/wav' })) };
      this._el.draftName.value = (name || 'My sound').slice(0, 40);
      this._el.addRow.hidden = true;
      this._el.draftRow.hidden = false;
      this._say(`New sound, ${(u8.length / rate).toFixed(1)} s. Listen to it, name it and save it.`);
      this._preview('draft');
    }

    _closeDraft() {
      if (this._playing === 'draft') { this._audio?.pause(); this._stopPreview(); }
      if (this._draft?.url) URL.revokeObjectURL(this._draft.url);
      this._draft = null;
      this._el.draftRow.hidden = true;
      this._el.addRow.hidden = false;
      this._say(null);
    }

    async _saveDraft() {
      if (!this._draft) return;
      const name = this._el.draftName.value.trim() || 'My sound';
      this._el.save.disabled = true;
      try {
        const { sound } = await this._hass.callWS({ type: `${DOMAIN}/sounds/add`, name, audio: base64(this._draft.audio) });
        this._closeDraft();
        await this._loadSounds(sound.id);
        this._say(`Saved "${sound.name}". Press Send to train to put it on the train.`);
      } catch (err) {
        this._say(`Couldn't save it: ${err.message || err}`, true);
      } finally {
        this._el.save.disabled = false;
      }
    }

    async _sendSound() {
      if (!this._selected) return;
      this._say(null);
      this._sendStarted = Date.now();
      this._updateSend();
      try {
        await this._hass.callWS({ type: `${DOMAIN}/sounds/send`, device_id: this._deviceId, sound_id: this._selected });
      } catch (err) {
        this._sendStarted = 0;
        this._say(err.message || String(err), true);
      }
    }

    _say(text, error = false) {
      this._message = text ? { text, error } : null;
      this._updateSend();
    }

    // The send button, progress bar and status line, from the purple tile entity's attributes.
    _updateSend() {
      const el = this._el, hass = this._hass;
      if (!el?.send) return;
      const ents = findEntities(hass, this._deviceId);
      const attrs = hass.states[ents.starTile]?.attributes || {};
      const connected = hass.states[ents.connected]?.state === 'on';
      const sending = attrs.upload === 'sending';
      if (sending || Date.now() - (this._sendStarted || 0) > 5000) this._sendStarted = sending ? this._sendStarted : 0;
      const busy = sending || !!this._sendStarted;
      const chosen = this._sounds.find((s) => s.id === this._selected);
      el.send.disabled = !connected || busy || !chosen;
      el.onTrain.textContent = attrs.custom_sound ? `On the train: ${attrs.custom_sound}` : '';
      el.progress.classList.toggle('failed', attrs.upload === 'failed');
      el.bar.style.width = `${sending ? attrs.upload_progress || 0 : attrs.upload === 'done' || attrs.upload === 'failed' ? 100 : 0}%`;
      let text = '', error = false;
      if (sending) text = `Sending… ${attrs.upload_progress || 0}%. Keep the train awake and close by.`;
      else if (this._sendStarted) text = 'Getting the train ready…';
      else if (this._message) ({ text, error } = this._message);
      else if (attrs.upload === 'done') text = `Sent. Drive over the purple tile to hear "${attrs.custom_sound}".`;
      else if (attrs.upload === 'failed') { text = `Couldn't send it: ${attrs.upload_error || 'the train stopped answering'}. Try again.`; error = true; }
      else if (!connected) text = 'Wake the train to send a sound to it.';
      else if (chosen) text = `Sends "${chosen.name}" and sets the purple tile to My sound. Takes about 20 seconds.`;
      el.status.textContent = text;
      el.status.classList.toggle('error', error);
    }

    _showSpeed(v) {
      // The card updates on every change anywhere in Home Assistant: redraw only when this one does.
      if (v === this._shownSpeed) return;
      this._shownSpeed = v;
      const angle = Math.max(-100, Math.min(100, v)) / 100 * 120;
      this._el.needle.setAttribute('transform', `rotate(${angle} 100 100)`);
      this._el.value.textContent = `${v > 0 ? '+' : ''}${Math.round(v)}%`;
    }

    _update(ents) {
      const hass = this._hass, el = this._el;
      const device = hass.devices?.[this._deviceId];
      el.plate.textContent = device?.name_by_user || device?.name || 'DUPLO Train';
      const tint = hass.states[ents.trainColour]?.state;
      el.card.dataset.tint = tint in TINTS ? tint : 'none';
      const connected = hass.states[ents.connected]?.state === 'on';
      el.conn.className = `led conn ${connected ? 'on green' : 'on red'}`;
      const low = hass.states[ents.batteryLow]?.state === 'on';
      const level = num(hass, ents.battery);
      // Same bands as the battery bar: green above 40 %, orange to 21 %, red (blinking) at 20 % or a low-voltage alert.
      const battColour = low || (level !== null && level <= 20) ? 'on red blink'
        : level !== null && level <= 40 ? 'on amber' : level !== null || connected ? 'on green' : '';
      el.batt.className = `led batt ${battColour}`;
      el.asleep.hidden = connected && !this._reconnectError;
      el.asleepText.textContent = this._reconnecting ? 'Connecting to the train…'
        : this._reconnectError ? `Couldn't reconnect: ${this._reconnectError}`
        : 'Asleep or out of range. Press the green button underneath the train, between the wheels, to wake it.';
      if (connected && !this._reconnecting) this._reconnectError = null;

      const motor = num(hass, ents.motor);
      const speed = motor ?? num(hass, ents.speed) ?? 0;
      const measured = num(hass, ents.measured);
      if (!this._dragging && !(Date.now() < (this._holdUntil || 0))) {
        el.lever.value = String(toLever(Math.round(speed / STEP) * STEP));
        this._sent = speed;
        this._showSpeed(speed);
      }
      // POWER: what the motor is given. SPEED: what the wheels actually do (the train's speedometer).
      const signed = (v) => (v === null ? '–' : `${v > 0 ? '+' : ''}${Math.round(v)}%`);
      el.readout.innerHTML = connected
        ? `<span title="How fast the wheels actually turn">SPEED ${signed(measured)}</span>`
        : '<span>OFFLINE</span>';

      const enabled = hass.states[ents.control]?.state === 'on';
      for (const b of [el.lever, el.up, el.down, el.stop, el.horn, ...el.colours]) b.disabled = !connected;
      const light = hass.states[ents.light]?.state;
      for (const b of el.colours) b.classList.toggle('selected', b.dataset.colour === light);
      el.sw.classList.toggle('on', enabled);
      for (const b of el.reconnectButtons) {
        b.hidden = !ents.reconnect;
        b.disabled = !enabled || !!this._reconnecting;
        b.classList.toggle('busy', !!this._reconnecting);
      }

      const volume = num(hass, ents.volume);
      el.volumeLine.hidden = !ents.volume;
      for (const b of [el.volume, el.volDown, el.volUp]) b.disabled = !connected;
      if (!this._volDragging && !(Date.now() < (this._volHoldUntil || 0))) {
        if (volume !== null) el.volume.value = String(volume);
        el.volValue.textContent = volume === null ? '–' : `${Math.round(volume)}%`;
      }
      el.starSection.hidden = !ents.starTile;
      const star = hass.states[ents.starTile]?.state;
      el.starName.textContent = (STAR_SOUNDS.find(([key]) => key === star) || [])[1] || '';
      const sendingNow = hass.states[ents.starTile]?.attributes?.upload === 'sending';
      for (const b of el.chips) {
        b.setAttribute('aria-pressed', String(b.dataset.star === star));
        b.disabled = !connected || sendingNow;
      }
      if (this._lastSent !== hass.states[ents.starTile]?.attributes?.upload) {
        if (sendingNow) this._message = null;
        this._lastSent = hass.states[ents.starTile]?.attributes?.upload;
      }
      if (SOUND_UPLOAD) this._updateSend();
      el.sw.setAttribute('aria-checked', String(enabled));

      const pct = num(hass, ents.battery);
      el.pct.textContent = pct === null ? '–' : `${Math.round(pct)}%`;
      el.charge.style.width = `${pct ?? 0}%`;
      el.charge.style.background = pct !== null && (pct <= 20 || low) ? '#ff3b30' : pct !== null && pct <= 40 ? '#ffb020' : '#3ddc63';
      const volts = num(hass, ents.voltage);
      const voltsUnit = hass.states[ents.voltage]?.attributes?.unit_of_measurement;
      el.volts.textContent = volts === null ? (low ? 'Low battery' : '') :
        `${(voltsUnit === 'mV' ? volts / 1000 : volts).toFixed(2)} V${low ? ' · low' : ''}`;

      const fired = hass.states[ents.tile];
      this._logTile(fired?.attributes?.event_type || hass.states[ents.lastTile]?.state, fired?.state);
      this._renderTiles();
    }
  }

  // A WAV file of unsigned 8-bit mono samples.
  function wavFile(u8, rate) {
    const buf = new ArrayBuffer(44 + u8.length), v = new DataView(buf);
    const text = (at, t) => [...t].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
    text(0, 'RIFF'); v.setUint32(4, 36 + u8.length, true); text(8, 'WAVEfmt ');
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, rate, true); v.setUint32(28, rate, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true);
    text(36, 'data'); v.setUint32(40, u8.length, true);
    new Uint8Array(buf, 44).set(u8);
    return buf;
  }

  function base64(u8) {
    let s = '';
    for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode(...u8.subarray(i, i + 0x8000));
    return btoa(s);
  }

  function ago(ms) {
    const s = Math.max(0, Math.round((Date.now() - ms) / 1000));
    if (s < 60) return `${s}s ago`;
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} d ago`;
  }

  class DuploTrainCardEditor extends HTMLElement {
    setConfig(config) { this._config = { ...config }; this._render(); }
    set hass(hass) { this._hass = hass; this._render(); }
    _render() {
      if (!this._hass || !this._config) return;
      if (!this._form) {
        this._form = document.createElement('ha-form');
        this._form.computeLabel = () => 'Train';
        this._form.addEventListener('value-changed', (ev) => {
          this._config = { ...this._config, ...ev.detail.value };
          this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: this._config }, bubbles: true, composed: true }));
        });
        this.appendChild(this._form);
      }
      this._form.hass = this._hass;
      this._form.schema = [{ name: 'device', required: true, selector: { device: { integration: DOMAIN } } }];
      this._form.data = this._config;
    }
  }

  if (!customElements.get('duplo-train-card')) customElements.define('duplo-train-card', DuploTrainCard);
  if (!customElements.get('duplo-train-card-editor')) customElements.define('duplo-train-card-editor', DuploTrainCardEditor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === 'duplo-train-card')) {
    window.customCards.push({ type: 'duplo-train-card', name: 'DUPLO train cab',
      description: 'Drive one LEGO DUPLO train: throttle, stop, horn, headlights, battery and tiles.', preview: true });
  }
})();
