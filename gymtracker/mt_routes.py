"""Muay Thai combo bag workouts (docs/PLAN-muay-thai-combos.md, concept 05 "Quick Dial").

Combos stay ordinary `gym_exercises` rows in cardio / muay_thai_bag, so every round is logged
through the normal /api/gym/log-set path (history, outbox, undo all unchanged). This module only
adds the side table `mt_combos` (strikes, where learned, tags, timing, spaced repetition) and the
full-screen workout page at /train/muay-thai.
"""
import json as _json
import re
from datetime import date as _date, timedelta as _td

from flask import Blueprint, render_template, request

from .gym_bank import _gym_db, gym_add_exercise, training_today

bp = Blueprint('muay_thai', __name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS mt_combos (
    exercise_id     INTEGER PRIMARY KEY REFERENCES gym_exercises(id) ON DELETE CASCADE,
    strikes         TEXT NOT NULL DEFAULT '[]',
    stance          TEXT NOT NULL DEFAULT 'orthodox',
    learned_at      TEXT,
    source          TEXT,
    note            TEXT,
    video_url       TEXT,
    tags            TEXT NOT NULL DEFAULT '[]',
    timing_ms       TEXT,
    timing_source   TEXT NOT NULL DEFAULT 'default',
    srs_level       INTEGER NOT NULL DEFAULT 0,
    srs_due         TEXT,
    srs_interval_d  REAL NOT NULL DEFAULT 0
)"""
_VALID = {'1', '2', '3', '4', '5', '6', 'LK', 'RK', 'LLK', 'RLK', 'LT', 'RT', 'LKN', 'RKN', 'LE', 'RE', 'CHK', 'SLP'}


_RATE_KEYS = "CREATE TABLE IF NOT EXISTS mt_rate_keys (key TEXT PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (datetime('now')))"
_KEY_RE = re.compile(r'[A-Za-z0-9_-]{8,64}')


def _ensure(conn):
    conn.execute(_SCHEMA)
    conn.execute(_RATE_KEYS)


def _body():
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else None


def _opt_str(d, key, limit):
    """None/missing -> ''; a string -> trimmed + capped; anything else -> ValueError (400)."""
    v = d.get(key)
    if v is None:
        return ''
    if not isinstance(v, str):
        raise ValueError(f'{key} must be text')
    return v.strip()[:limit]


def _is_bag(conn, exercise_id):
    return conn.execute("SELECT 1 FROM gym_exercises WHERE id = ? AND muscle_group = 'cardio' AND function = 'muay_thai_bag'",
                        (exercise_id,)).fetchone() is not None


def _clean_strikes(v):
    if not isinstance(v, list):
        return None
    out = [str(x).upper() for x in v][:12]
    return out if out and all(x in _VALID for x in out) else None


def _is_free(name):
    return (name or '').strip().lower().replace(' ', '') == 'freeflow'


@bp.route('/train/muay-thai')
def mt_page():
    return render_template('muay_thai_yant.html')


@bp.route('/train/muay-thai/quick')
def mt_quick():
    return render_template('muay_thai.html')


@bp.route('/api/mt/combos')
def mt_combos():
    today = training_today()
    conn = _gym_db()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT e.id, e.name, e.created_at, m.strikes, m.learned_at, m.source, m.note, m.video_url, m.tags, "
            "       m.timing_ms, m.timing_source, m.srs_level, m.srs_due, m.srs_interval_d, "
            "       (SELECT COUNT(*) FROM gym_progression p WHERE p.exercise_id = e.id) AS rounds "
            "FROM gym_exercises e LEFT JOIN mt_combos m ON m.exercise_id = e.id "
            "WHERE e.muscle_group = 'cardio' AND e.function = 'muay_thai_bag' "
            "  AND e.archived_at IS NULL AND e.is_enabled = 1 "
            "ORDER BY e.sort_order, e.id").fetchall()
        conn.commit()
    finally:
        conn.close()
    free_id, combos = None, []
    for r in rows:
        if _is_free(r['name']):
            free_id = r['id']
            continue
        combos.append({
            'id': r['id'], 'name': r['name'],
            'codes': _json.loads(r['strikes']) if r['strikes'] else None,
            'learned': r['learned_at'] or (r['created_at'] or today)[:10],
            'source': r['source'] or '', 'note': r['note'] or '', 'video': r['video_url'] or '',
            'tags': _json.loads(r['tags']) if r['tags'] else [],
            'timing': _json.loads(r['timing_ms']) if r['timing_ms'] else None,
            'timingSrc': r['timing_source'] or 'default',
            'level': r['srs_level'] or 0, 'due': r['srs_due'] or today,
            'interval': r['srs_interval_d'] or 0, 'rounds': r['rounds'] or 0,
        })
    return {'ok': True, 'today': today, 'freeflow_id': free_id, 'combos': combos}


@bp.route('/api/mt/combo', methods=['POST'])
def mt_combo_add():
    d = _body()
    if d is None:
        return {'ok': False, 'error': 'Expected a JSON object.'}, 400
    raw = d.get('codes')
    if not isinstance(raw, list) or not raw or len(raw) > 12:
        return {'ok': False, 'error': 'Add 1–12 strikes.'}, 400
    codes = _clean_strikes(raw)
    if not codes:
        return {'ok': False, 'error': 'Unknown strike in the combo.'}, 400
    try:
        name = _opt_str(d, 'name', 80)
        source = _opt_str(d, 'source', 60)
        note = _opt_str(d, 'note', 400)
        video = _opt_str(d, 'video', 400)
    except ValueError as e:
        return {'ok': False, 'error': str(e)}, 400
    tags = d.get('tags') or []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        return {'ok': False, 'error': 'tags must be a list of text'}, 400
    if not name:
        return {'ok': False, 'error': 'Name required.'}, 400
    ok, err = gym_add_exercise(name=name, tier=3, muscle_group='cardio', function='muay_thai_bag',
                               is_enabled=True, tracking_type='time', sort_order=50)
    if not ok:
        return {'ok': False, 'error': err}, 400
    conn = _gym_db()
    try:
        _ensure(conn)
        ex = conn.execute("SELECT id FROM gym_exercises WHERE name = ? AND function = 'muay_thai_bag' "
                          "ORDER BY id DESC LIMIT 1", (name,)).fetchone()
        if not ex:
            return {'ok': False, 'error': 'The combo was not saved.'}, 400
        conn.execute("INSERT OR REPLACE INTO mt_combos (exercise_id, strikes, learned_at, source, note, video_url, tags, "
                     "timing_source, srs_level, srs_due, srs_interval_d) VALUES (?,?,?,?,?,?,?,?,0,?,0)",
                     (ex['id'], _json.dumps(codes), training_today(), source, note, video,
                      _json.dumps([t[:20] for t in tags][:8]), 'pending-video' if video else 'default', training_today()))
        conn.commit()
        return {'ok': True, 'id': ex['id']}
    finally:
        conn.close()


@bp.route('/api/mt/combo/<int:exercise_id>/strikes', methods=['POST'])
def mt_combo_strikes(exercise_id):
    """Backfill strikes for a combo that only had a name (e.g. '1 2 3' from before this feature)."""
    d = _body() or {}
    codes = _clean_strikes(d.get('codes'))
    if not codes:
        return {'ok': False, 'error': 'Invalid strikes'}, 400
    conn = _gym_db()
    try:
        _ensure(conn)
        if not _is_bag(conn, exercise_id):
            return {'ok': False, 'error': 'Not a bagwork combo'}, 404
        conn.execute("INSERT INTO mt_combos (exercise_id, strikes, srs_due) VALUES (?,?,?) "
                     "ON CONFLICT(exercise_id) DO UPDATE SET strikes = excluded.strikes",
                     (exercise_id, _json.dumps(codes), training_today()))
        conn.commit()
        return {'ok': True}
    finally:
        conn.close()


@bp.route('/api/mt/rate', methods=['POST'])
def mt_rate():
    """End-of-session rating → spaced repetition (PLAN §4).
    crisp: level+1, interval×2.2 (first: 3 d) · ok: interval×1.3 (min 2 d) · sloppy: level−1 (min 1), back tomorrow."""
    d = _body()
    if d is None or not isinstance(d.get('ratings', {}), dict):
        return {'ok': False, 'error': 'Expected {ratings: {id: rating}}.'}, 400
    ratings = d.get('ratings') or {}
    key = d.get('key')
    if key is not None and not (isinstance(key, str) and _KEY_RE.fullmatch(key)):
        return {'ok': False, 'error': 'Invalid key'}, 400
    today = training_today()
    out = {}
    conn = _gym_db()
    try:
        _ensure(conn)
        if key:
            if conn.execute("SELECT 1 FROM mt_rate_keys WHERE key = ?", (key,)).fetchone():
                return {'ok': True, 'duplicate': True, 'results': {}}   # a retried Seal: already applied
            conn.execute("INSERT INTO mt_rate_keys (key) VALUES (?)", (key,))
        for sid, rating in ratings.items():
            try:
                eid = int(sid)
            except (TypeError, ValueError):
                continue
            if rating not in ('crisp', 'ok', 'sloppy') or not _is_bag(conn, eid):
                continue
            conn.execute("INSERT OR IGNORE INTO mt_combos (exercise_id, srs_due) VALUES (?,?)", (eid, today))
            r = conn.execute("SELECT srs_level, srs_interval_d FROM mt_combos WHERE exercise_id = ?", (eid,)).fetchone()
            if not r:
                continue
            lvl, iv = r['srs_level'] or 0, r['srs_interval_d'] or 0
            before = lvl
            if rating == 'crisp':
                lvl, iv = min(5, lvl + 1), (iv * 2.2 if iv else 3)
            elif rating == 'ok':
                iv = max(2, (iv or 1) * 1.3)
            else:
                lvl, iv = max(1, lvl - 1), 1
            if before == 0 and rating != 'sloppy':
                lvl = max(1, lvl)
            due = (_date.fromisoformat(today) + _td(days=round(iv))).isoformat()
            conn.execute("UPDATE mt_combos SET srs_level = ?, srs_interval_d = ?, srs_due = ? WHERE exercise_id = ?",
                         (lvl, iv, due, eid))
            out[eid] = {'before': before, 'after': lvl, 'due': due}
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'results': out}
