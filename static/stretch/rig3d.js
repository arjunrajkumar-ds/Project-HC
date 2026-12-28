/* rig3d.js — alias: the stretch figure now lives in static/mt/mannequin.js (createStretch). */
window.StretchRig = { create: host => (window.MTMannequin && MTMannequin.createStretch ? MTMannequin.createStretch(host) : null) };
