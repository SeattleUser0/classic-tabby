/* SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception */
/*
 * app/transfer.c — the project-library SysEx protocol (the workbench's USB link to the device)
 *
 * Classic Tabby revision log (the upstream file had no header; earlier Classic Tabby changes are
 * marked "Task NN" where they are)
 *   v0.12 2026-12-10  tabby-v2.0: command 29 op 6 may press > (physical 3) on the MENU page (not a question, not SONG > SAVE).
 *   v0.11 2026-11-16  Command 25 takes request 11 (the flash part page, app/diag.c v0.8) in every build.
 *   v0.10 2026-11-14  Task 17 Goal 3: capability flag bit 4 (song record version 3).
 *   v0.9  2026-11-14  Task 17: transfer kind 9 (one block as stored, with its format byte; download only); capability
 *                     flag bit 3 (v3 clips).
 *   v0.8  2026-11-13  Task 17: the remote status carries CLOCK (byte 13); command 25 takes request 10 (the F + G page).
 *   v0.7b 2026-11-12  Task 16 Goal 5 (branch mc707-phase2): a kind-6 download of a v3 block is handed over as v2 (or refused),
 *                     kind 7 accepts block records of format 2.
 *   v0.7  2026-11-12  Task 16 Goal 3: the remote status carries the follow state (byte 12 of the payload).
 *   v0.6  2026-11-11  Task 16 Goal 1: command 29, remote control in every build (status, song select, play,
 *                     stop, jump to a row, A2 on / off, panel-key injection with a 5 s watchdog); capability
 *                     flag bit 2. No command writes flash: the SAVE button cannot be injected, a song
 *                     play / select only reads. Command 25 requests 7-9 (the A2 page, A2 off / on) are in
 *                     every build: A2 is the normal build's default.
 *   v0.5  2026-11-10  Task 15 Step 4: CT_A2 builds accept command 25 requests 7, 8 and 9 (the A2
 *                     page, A2 off, A2 on; app/diag.h). The normal build still stops at 6.
 *   v0.4  2026-11-10  Task 13 Step 1 (option B): a new request (not a cached retry, not MMC) waits
 *                     for a later pass while this pass is over its budget (app/diag.h), at most
 *                     CT_PASS_DEFER_MAX passes in a row; command 25 accepts request 6 (page 6).
 *   v0.3  2026-11-08  Task 12 A4: the counters (command 25), transfer kind 8 and capability bits 6
 *                     and 7 are in every build; only command 26 (the remote ACTIONS / song commands)
 *                     stays in the diagnostic build. Command 25 requests 4 and 5: the loop profile.
 *   v0.2  2026-11-08  Task 12 A3: no flash write while the transport runs (ct_transport_running):
 *                     uploads of the flash kinds 5-8 are refused at begin and at finish, project
 *                     save (command 7, in project.c), Bluetooth writes (24), ERASE OLD DATA (28)
 *                     and the diag COMPACT / ERASE (26) answer code 76. Reads stay allowed.
 *                     Command 27 sets flag bit 0 and appends out[7], the transport state now.
 *   v0.1  2026-11-08  Task 12 A1: command 27, the Classic Tabby capability reply (version, feature
 *                     flags, USER size), and command 28, ERASE OLD DATA from the workbench (needs
 *                     the five confirm bytes "ERASE"; refused unless song storage reports OLD DATA).
 */
#include "instrument.h"
#include "tuning_hook.h"
#include "fm_patch.h"
#include "song.h"
#include "fm1_engine_control.h"
#include "smk37_controls.h"   /* Task 16: remote key injection */
#include "clip_v3.h"   /* Task 16 Goal 5 */
#include "diag.h"   /* Classic Tabby Task 11: kind 8 and command 25 (every build since Task 12 A4) */
/* Task 12: command 27 feature flags (bit 0: flash writes refused while the transport runs, A3;
 * bit 1: command 28 ERASE OLD DATA, A1). */
#define CT_CAPABILITY_FLAGS 31U  /* v0.6: bit 2 = command 29, remote control (Task 16); v0.9: bit 3 = v3 clips (block format 2 plays whole, kind 9 raw block download, rows of up to 128 steps; Task 17); v0.10: bit 4 = song record version 3 (scenes, Task 17 Goal 3) */
/* Task 12 A3: the transfer kinds whose upload writes flash: 5 song record (and delete), 6 block,
 * 7 block batch, 8 device settings. Kinds 0-3 (workspace, FM patch, timbre, tuned workspace) only
 * change RAM; the project reaches flash through command 7, which project.c refuses while playing. */
static int kind_writes_flash(unsigned kind) { return kind >= 5 && kind <= 8; }
#include <stdlib.h>
#include <string.h>

/* Project transfer protocol: F0 7D 'F' 'M' 02 cmd token-lo token-hi packed checksum F7.
 * Packing is an LSB-first stream of 8-bit bytes in 7-bit MIDI data. Checksum
 * makes the sum from 7D through checksum zero modulo 128. Replies set cmd bit
 * 6, and begin with status (0 success, 1 empty, 64-error for negative errors).
 * One request at a time; exact retries receive the cached reply. Each reply
 * fits the SDK's 128-byte outgoing queue. Audio never handles file transfers.
 */
#ifdef FM1_HOST_TEST
#include <stdatomic.h>
#define TRANSFER_WORD _Atomic(unsigned)
#else
#define TRANSFER_WORD volatile unsigned
#endif
static struct { uint8_t bytes[192], source; TRANSFER_WORD length; } incoming;
static struct reply_cache {
    uint8_t request[192], reply[96];
    unsigned request_length, reply_length, pending;
    uint32_t started;
} replies[3];
static unsigned session_source;
static uint32_t last_activity;
static uint8_t *transfer;
static unsigned transfer_size, transferred, transfer_kind, transfer_target, transfer_writing;
static void barrier(void)
{
#ifndef FM1_HOST_TEST
    __asm__ volatile("csync" ::: "memory");
#endif
}
void fm1_app_sysex(const uint8_t *m, size_t n)
{
    if (!m || n < 6 || n > sizeof incoming.bytes || m[0] != 0xf0 || m[n - 1] != 0xf7 ||
        incoming.length)
        return;
    if (!(n >= 8 && m[1] == 0x7d && m[2] == 'F' && m[3] == 'M' && m[4] == 2) &&
        !(n == 6 && m[1] == 0x7f && (m[2] == 0 || m[2] == 0x7f) && m[3] == 6) &&
        !(n == 163 && m[1] == 0x43 && m[2] < 16 && m[3] == 0 && m[4] == 1 && m[5] == 27))
        return;
    incoming.source = (uint8_t)fm1_midi_input_source();
    memcpy(incoming.bytes, m, n);
    barrier();
    incoming.length = (unsigned)n;
    fm1_control_request();
}
static void transfer_cancel(void)
{
    free(transfer);
    transfer = NULL;
    transfer_size = transferred = transfer_writing = 0;
}
void groove_transfer_init(void)
{
    transfer_cancel();
    incoming.length = 0; memset(replies,0,sizeof replies);
    session_source = FM1_MIDI_USB;
}
static int transfer_begin(unsigned kind, unsigned target, unsigned size, unsigned writing)
{
    /* Kind 4 (DX7 library bank) is gone with the user library (Task 03 a). Kinds 5 (song
     * record, 4096 bytes, target = song) and 6 (one block payload, target = song << 16 |
     * id) are song storage (Task 03 d, assessment 9.9 v0.4). Kind 7 (Task 03 e, 9.9 v0.5)
     * is a block batch: upload only, target = song, size = stream length. */
    if (kind == 5 && (target >= SONG_SONGS || size != SONG_RECORD_BYTES)) return GROOVE_PROJECT_INVALID;
    /* Task 05 (9.12): kind 6 carries payload format 1 (timed notes) both ways; the device
     * upgrades a stored v1 block on download. v1 payloads travel in kind-7 streams only. */
    if (kind == 6 && ((target >> 16) >= SONG_SONGS || !(target & 0xffffU) ||
                      size < SONG_PAYLOAD_MIN || size > SONG_PAYLOAD_MAX)) return GROOVE_PROJECT_INVALID;
    if (kind == 7 && (!writing || target >= SONG_SONGS || size < SONG_BLOCK_HEADER + SONG_PAYLOAD_V3_MIN ||
                      size > SONG_BATCH_BYTES)) return GROOVE_PROJECT_INVALID;
    /* Task 11: kind 8 = the device and session settings (40 bytes, target 0), both ways. */
    if (kind == 8 && (target || (size != CT_SETTINGS_BYTES && !(writing && size == CT_SETTINGS_V1_BYTES)))) return GROOVE_PROJECT_INVALID;   /* tabby-v1.8: a version-1 block (40) is still taken */
    if (kind == 4 || kind > 8 || (kind == 1 && (target >= GROOVE_TRACKS || size != 156)) ||
        (kind == 2 && (target >= GROOVE_TRACKS || size != sizeof(struct groove_preset))) ||
        (!kind && (target || (size != GROOVE_PROJECT_BYTES && size != GROOVE_PROJECT_LEGACY_BYTES &&
                              (!writing || size != GROOVE_PROJECT_TUNED_BYTES)))) ||
        (kind == 3 && (target || size != GROOVE_PROJECT_TUNED_BYTES)))
        return GROOVE_PROJECT_INVALID;
    if (transfer && transfer_size == size) {
        /* A new session replaces the old one; equal sizes need no new block. */
        memset(transfer, 0, size);
    } else {
        uint8_t *next = calloc(1, size);
        if (!next)
            return GROOVE_PROJECT_MEMORY;
        transfer_cancel();
        transfer = next;
    }
    transfer_size = size;
    transferred = 0;
    transfer_kind = kind;
    transfer_target = target;
    transfer_writing = writing;
    return 0;
}
static unsigned get16(const uint8_t *p) { return p[0] | (unsigned)p[1] << 8; }
static uint32_t get32(const uint8_t *p)
{ return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static void put32(uint8_t *p, uint32_t value)
{ for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(value >> (i * 8U)); }

/* ---- Task 16 Goal 1: command 29, remote control (every build) ---------------------------------
 * The unattended tests (SPEC 17.10) drive the device from the NUC through this command instead of
 * through a person at the panel. Data byte 0 is the operation; every reply is the status below
 * unless the operation reads nothing. No operation writes flash:
 *   {}  or {0}         status, 12 bytes: [0] reply version 1, [1] screen page (app/screen.c enum:
 *                      11 SOURCE, 12 ACTIONS, 19 SONG, 20 TRACK_LAUNCH, 0 OVERVIEW ...), [2] song
 *                      state (0 stopped, 1 playing, 2 stopping), [3] loaded song (255 none), [4] the
 *                      playing row, [5] queued jump row (255 none), [6] A2 on, [7] SHIFT held,
 *                      [8] a transport runs (song or stock sequencer), [9..10] bar (u16 LE), [11] the
 *                      ACTIONS entry selected
 *   {1, song}          select a song: load it and make it the SONG page's song (refused while playing)
 *   {2} / {2, song}    PLAY the loaded song (or load song and play it): the SONG page's PLAY
 *   {3}                STOP
 *   {4, row}           queue a jump to a row (the SONG page's pad): refused unless playing
 *   {5, 0|1}           A2 off / on (the ACTIONS switch)
 *   {6, kind, id, v}   inject a panel event: kind 0 button (physical id 0..17), 1 key (0..36),
 *                      3 pad (0..15), 4 encoder (0..7, v is a signed detent count as a byte);
 *                      v = 0 releases, 1..127 presses (key and pad velocity). Press, hold and release
 *                      are separate calls; a held control is released by itself 5 s after the last
 *                      remote call (the watchdog in groove_remote_poll). Physical button 3 is the
 *                      firmware's SAVE (4th button in the left group): refused (code -7), because the
 *                      button writes flash and it also confirms the ACTIONS erase; tabby-v2.0: allowed on the
 *                      MENU page only, not on a question nor on SONG > SAVE, where it only moves through the menu
 *   {7}                release everything this command holds
 *   {9, track, row}    Task 17: launch that row's pattern on the track at the next master cycle
 *   {10, track}        stop the track at the next master cycle
 *   {11, track}        back to the song at the next master cycle (255: every track)
 * The status is 14 bytes from v0.8: [13] CLOCK (0 INT, 1 MIDI). */
static uint32_t remote_buttons, remote_pads, remote_at, remote_held_since;
/* tabby-v1.4: what a remote command presses is marked in the input log: only the panel's own events count as phantom */
static void remote_event(unsigned kind, unsigned id, int value) { uint8_t was = ct_input_source; ct_input_source = 1; smk37_control_event(kind, id, value); ct_input_source = was; }
static uint64_t remote_keys;   /* 37 keys: more than 32 bits (cppcheck found the shift by 36 in the first draft) */
static void remote_release_all(void)
{
    for (unsigned i = 0; i < 18; ++i) if (remote_buttons & (1U << i)) remote_event(SMK37_BUTTON, i, 0);
    for (unsigned i = 0; i < 37; ++i) if ((remote_keys >> i) & 1U) remote_event(SMK37_KEY, i, 0);
    for (unsigned i = 0; i < 16; ++i) if (remote_pads & (1U << i)) remote_event(SMK37_PAD, i, 0);
    remote_buttons = remote_keys = remote_pads = 0;
}
/* Control task, every poll: the watchdog (a lost PC must not leave SHIFT held). */
static void groove_remote_poll(uint32_t now)
{
    unsigned held = remote_buttons || remote_keys || remote_pads;
    if (held && now - remote_at > 5000U) remote_release_all();
    /* tabby-v1.5 (the user's answer of 2026-11-24): and after 30 s whatever else arrives. A test tool that died between
     * its KNOB BANK down and up left KNOB BANK held for as long as other remote commands kept coming, and the next pad
     * 9 to 16 from any tool muted a track. Nothing a tool does holds a key for 30 s. */
    if (!held) remote_held_since = now;
    else if (now - remote_held_since > 30000U) { remote_release_all(); remote_held_since = now; }
}
static void remote_status(uint8_t *out, unsigned *count)
{
    struct song_status st; song_status_read(&st);
    out[0] = 1; out[1] = (uint8_t)ct_screen_page(); out[2] = st.playing; out[3] = st.song;
    out[4] = st.playing ? st.row : 255; out[5] = st.queued; out[6] = (uint8_t)ct_a2_get();
    out[7] = (uint8_t)smk37_shift(); out[8] = (uint8_t)ct_transport_running();
    out[9] = (uint8_t)st.bar; out[10] = (uint8_t)(st.bar >> 8); out[11] = (uint8_t)ct_screen_action();
    out[12] = st.follow;   /* v0.7: external clock follow state (song.h: 0 off, 1 armed, 4 running, 5 held, 6 lost, 7 stopped) */
    out[13] = (uint8_t)groove_clock_mode();   /* v0.8: CLOCK (0 INT, 1 MIDI) */
    *count = 14;
}
static int remote(const uint8_t *data, unsigned n, uint8_t *out, unsigned *count)
{
    unsigned op = n ? data[0] : 0;
    int r;
    remote_at = fm1_millis();
    if (op == 0 && n <= 1) { remote_status(out, count); return 0; }
    if (op == 1 && n == 2 && data[1] < SONG_SONGS) {
        if (song_playing()) return GROOVE_PROJECT_PLAYING;
        r = song_load(data[1]);
        if (r == SONG_EMPTY) ct_screen_song_select(data[1]);   /* tabby-v04.21: an empty slot is selected too (NEW SONG works on it); the reply is still the error */
        if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY;
        ct_screen_song_select(data[1]);
    } else if (op == 2 && (n == 1 || (n == 2 && data[1] < SONG_SONGS))) {
        if (song_playing()) return GROOVE_PROJECT_INVALID;
        if (n == 2 && song_loaded() != data[1]) {
            r = song_load(data[1]);
            if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY;
            ct_screen_song_select(data[1]);
        }
        if (song_loaded() == SONG_NONE) return GROOVE_PROJECT_EMPTY;
        r = song_play();
        if (r < 0) return r;   /* a positive result is not an error (command 26 does the same) */
    } else if (op == 3 && n == 1) song_stop();
    else if (op == 4 && n == 2) {
        if (song_queue_jump(data[1])) return GROOVE_PROJECT_INVALID;
    } else if (op == 5 && n == 2 && data[1] <= 1) ct_a2_set(data[1]);
    else if (op == 6 && n == 4) {
        unsigned kind = data[1], id = data[2];
        int v = kind == SMK37_ENCODER ? (int)(int8_t)data[3] : (int)data[3];
        /* tabby-v2.0: > (physical 3) only on the MENU page and never on a question or SONG > SAVE (ct_screen_remote_enter_ok):
         * there it only moves through the menu (the workflows of docs/WORKFLOWS.md); elsewhere it writes flash or confirms */
        if (kind == SMK37_BUTTON && id < 18 && (id != 3 || (v ? ct_screen_remote_enter_ok() : (remote_buttons >> 3) & 1U))) {
            if (v) remote_buttons |= 1U << id; else remote_buttons &= ~(1U << id);
            remote_event(SMK37_BUTTON, id, v ? 1 : 0);
        } else if (kind == SMK37_KEY && id < 37) {
            if (v) remote_keys |= (uint64_t)1 << id; else remote_keys &= ~((uint64_t)1 << id);
            remote_event(SMK37_KEY, id, v);
        } else if (kind == SMK37_PAD && id < 16) {
            if (v) remote_pads |= 1U << id; else remote_pads &= ~(1U << id);
            remote_event(SMK37_PAD, id, v);
        } else if (kind == SMK37_ENCODER && id < 8) remote_event(SMK37_ENCODER, id, v);
        else return GROOVE_PROJECT_INVALID;
    } else if (op == 7 && n == 1) remote_release_all();
    /* Task 17 Goal 3: the track queues by remote command (they land on the next master cycle, as from the panel):
     * {9, track, row} launch the track's pattern of that row, {10, track} stop the track, {11, track} bring it back to
     * the song (track 255: every track). Refused unless a song plays; an empty pattern is refused. */
    else if (op == 9 && n == 3 && data[1] < SONG_TRACKS) { r = song_track_launch(data[1], data[2]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    else if (op == 10 && n == 2 && data[1] < SONG_TRACKS) { r = song_track_stop(data[1]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    else if (op == 11 && n == 2 && (data[1] < SONG_TRACKS || data[1] == 255)) {
        if (data[1] == 255) song_track_attach_all(); else { r = song_track_attach(data[1]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    }
    /* Task 17 Goal 4: {12} reads the CLIPS / SCENES page (ct_screen_clips_read: page, track, banks, selected clip, per
     * pad its state and LED colour); {13, track, place} launches the track's clip in a place (as its pad does);
     * {14, track} takes the track's queue back. */
    else if (op == 12 && n == 1) { out[0] = 2; *count = 1 + ct_screen_clips_read(out + 1); return 0; }
    else if (op == 13 && n == 3 && data[1] < SONG_TRACKS) { r = song_clip_launch(data[1], data[2]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    else if (op == 14 && n == 2 && data[1] < SONG_TRACKS) { r = song_track_unqueue(data[1]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    /* Goal 6: {15} reads the STEP page (ct_screen_steps_read); {16, 1} saves the edited clip (as the 4th left button on
     * that page; refused while a transport runs), {16, 2} discards the edit, {16, 3, track, place} opens the STEP page
     * on a clip. */
    else if (op == 15 && n == 1) { out[0] = 3; *count = 1 + ct_screen_steps_read(out + 1); return 0; }
    else if (op == 16 && n == 2 && data[1] == 1) { r = song_edit_save(); if (r) return r == SONG_BUSY ? GROOVE_PROJECT_PLAYING : r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    else if (op == 16 && n == 2 && data[1] == 2) song_edit_discard();
    else if (op == 16 && n == 4 && data[1] == 3) { r = ct_screen_steps_open(data[2], data[3]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    /* tabby-v04.10: {16, 4} does what the 4th left button does on the CLIP SETTING page (that button cannot be
     * injected); {17} reads the page (ct_screen_setup_read). */
    else if (op == 16 && n == 2 && data[1] == 4) { if (ct_screen_setup_do()) return GROOVE_PROJECT_INVALID; }
    /* tabby-v04.21: {16, 5} does what the > button does on the ACTIONS page while NEW SONG is selected. */
    else if (op == 16 && n == 2 && data[1] == 5) { if (ct_screen_action_do()) return GROOVE_PROJECT_INVALID; }
    else if (op == 17 && n == 1) { out[0] = 4; *count = 1 + ct_screen_setup_read(out + 1); return 0; }
    /* tabby-v1.7.3 (docs/CONTROL-MAP.md 23): {16, 6, track, source} gives a track an engine (0..4), EXT (6) or EMPTY (7),
     * as > on the SOURCE page does (the device test run-source.py); the reply's code is the SDK's (-8: no memory). */
    else if (op == 16 && n == 4 && data[1] == 6) { r = ct_track_source_set(data[2], data[3]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
    /* tabby-v04.22: {18} reads the playing state of the panel: the focus (0 keys, 1 pads), the tracks NOTE REPEAT holds
     * repeating (bit t), the ARP switch of every track (bit t), the key track and the pad track. */
    else if (op == 18 && n == 1) {
        unsigned arp = 0; for (unsigned t = 0; t < GROOVE_TRACKS && t < 8; ++t) arp |= groove_arp_enabled(t) << t;
        out[0] = 5; out[1] = (uint8_t)smk37_pad_focus(); out[2] = (uint8_t)(smk37_note_repeat() & 127U); out[3] = (uint8_t)(smk37_note_repeat() >> 7);
        out[4] = (uint8_t)(arp & 127U); out[5] = (uint8_t)(arp >> 7); out[6] = (uint8_t)smk37_performance_track(0); out[7] = (uint8_t)smk37_performance_track(1);
        out[8] = (uint8_t)groove_arp_setting(smk37_performance_track(0), 0); *count = 9; return 0;
    }
    /* tabby-v1.2: {19, what[, offset low, mid, high]} the screen copy (app/screen.c ct_screen_shot): 0 its state, 1 on,
     * 2 freeze when the picture is whole, 6 freeze now, 7 take a freeze request back, 3 read from a pixel offset, 4 the colours of a band (the offset is the band, 0 to 14), 5 off, 8 the largest block the heap gives now, 9 the eight tracks' levels. It reads
     * what was handed to the LCD; nothing on the panel changes. */
    else if (op == 19 && (n == 2 || n == 5)) {
        r = ct_screen_shot(data[1], n == 5 ? data[2] | (unsigned)data[3] << 8 | (unsigned)data[4] << 16 : 0, out + 1);
        if (r < 0) return data[1] == 1 ? GROOVE_PROJECT_MEMORY : GROOVE_PROJECT_INVALID;
        out[0] = 6; *count = 1U + (unsigned)r; return 0;
    }
    /* tabby-v1.4: {20, what[, index lo, mid, hi]}: the input log (ct_input_read: 0 counts, 1 events from an index, 2 the
     * analog controls, 3 reset, 4 the pads' near misses and resting levels). Read only, except the reset of the log. */
    else if (op == 20 && (n == 2 || n == 5)) {
        r = ct_input_read(data[1], n == 5 ? data[2] | (unsigned)data[3] << 8 | (unsigned)data[4] << 16 : 0, out + 1);
        if (r < 0) return GROOVE_PROJECT_INVALID;
        out[0] = 7; *count = 1U + (unsigned)r; return 0;
    }
    else return GROOVE_PROJECT_INVALID;
    remote_status(out, count);
    return 0;
}
static int command(unsigned cmd, const uint8_t *data, unsigned n, uint8_t *out, unsigned *count)
{
    int r = GROOVE_PROJECT_INVALID;
    *count = 0;
#ifdef CT_A2
    ct_late_remote(cmd, n ? data[0] : 0);   /* tabby-v1.3: the worst-lateness record names the last command */
#endif
    { extern uint32_t ct_usb_at; ct_usb_at = fm1_millis(); }   /* tabby-v1.4: the pad captures' context */
    /* Task 12 A1: command 27, the Classic Tabby capability reply. A new command, so pages older
     * than tabby-v04.0 never see it (they read 21 and 22 with fixed lengths). Reply:
     *   out[0]    version of this reply (1)
     *   out[1..2] feature flags, u16 LE: bit 0 flash writes are refused while the transport runs
     *             (Task 12 A3, reply code 76), bit 1 command 28 (ERASE OLD DATA), bits 2.. later
     *   out[3..6] the USER size the build reserves (CT_USER_BYTES: 471040 normal, 536576 old)
     *   out[7]    A3: 1 while the transport runs now (song or stock sequencer); the workbench reads
     *             it before every write and sends nothing while it is 1
     * Later versions only append. */
    if (cmd == 27 && !n) {
        out[0] = 1; out[1] = CT_CAPABILITY_FLAGS & 255; out[2] = CT_CAPABILITY_FLAGS >> 8;
        put32(out + 3, CT_USER_BYTES);
        out[7] = (uint8_t)ct_transport_running();
        *count = 8; return 0;
    }
    /* Task 12 A1: ERASE OLD DATA from the workbench, the same erase as the confirmed ACTIONS entry
     * (song_storage_initialize: one old-data sector per poll; projects, tunings and settings are
     * not touched). The five bytes "ERASE" are the workbench's confirmation. */
    if (cmd == 29) return remote(data, n, out, count);   /* Task 16 */
    if (cmd == 28) {
        if (n != 5 || memcmp(data, "ERASE", 5)) return GROOVE_PROJECT_INVALID;
        if (ct_transport_running()) return GROOVE_PROJECT_PLAYING;
        return song_storage_initialize() ? GROOVE_PROJECT_INVALID : 0;
    }
    /* Additive capability reply; command 21 retains its old exact layout. */
    if (cmd == 22 && !n) {
        /* Classic Tabby (Task 03 a): no DX7 user library (0 banks, unavailable) and no
         * sample bank (limit 0); bit 2 of out[8] announces song storage (checkpoint d),
         * bit 3 the batched block upload, transfer kind 7 (checkpoint e). */
        out[0]=1; out[1]=128; out[2]=0; out[3]=0;
        put32(out+4,0); out[8]=63; /* session roles, extended delay, song storage, batches, timed notes (Task 05, bit 4), Bluetooth settings (Task 06, bit 5) */
        out[8]=255; /* Task 11: + bit 6 diagnostic counters (command 25), bit 7 settings transfer kind 8 */
        *count=9; return 0;
    }
#ifdef CT_DIAG
    if (cmd == 26 && n <= 2) {
        /* Task 11B (diagnostic build only): what the ACTIONS page shows, and the song
         * transport, for the unattended hardware run (docs/BUILD.md 25). No data: reply
         * {fm1_flash_size u32, song storage state u8, playing u8, loaded song u8, free u32,
         * reclaimable u32} (15 bytes). {0}: stop the song. {1, song}: load it if needed and
         * play it, as PLAY on the SONG page does. {2}: COMPACT SONG STORAGE, refused while a
         * song plays, as the ACTIONS entry is. {3}: ERASE OLD SAMPLE/DX7 (the confirmed ACTIONS
         * entry; refused unless the storage reports OLD DATA). */
        if (!n) {
            uint32_t free_bytes = 0, reclaim = 0;
            unsigned st = song_storage_state();
            if (st == SONG_STORAGE_READY) (void)song_storage_status(&free_bytes, &reclaim);
            put32(out, fm1_flash_size()); out[4] = (uint8_t)st;
            out[5] = (uint8_t)song_playing(); out[6] = (uint8_t)song_loaded();
            put32(out + 7, free_bytes); put32(out + 11, reclaim);
            *count = 15; return 0;
        }
        if (n == 1 && !data[0]) { song_stop(); return 0; }
        if (n == 2 && data[0] == 1 && data[1] < SONG_SONGS) {
            if (song_playing()) return GROOVE_PROJECT_INVALID;
            if (song_loaded() != data[1]) { r = song_load(data[1]); if (r) return r < 0 ? r : GROOVE_PROJECT_EMPTY; }
            r = song_play();
            return r < 0 ? r : 0;
        }
        if (n == 1 && data[0] >= 2 && ct_transport_running()) return GROOVE_PROJECT_PLAYING;   /* Task 12 A3 */
        if (n == 1 && data[0] == 2) return song_storage_compact();
        if (n == 1 && data[0] == 3) return song_storage_initialize() ? GROOVE_PROJECT_INVALID : 0;
        return GROOVE_PROJECT_INVALID;
    }
#endif   /* CT_DIAG: command 26 only (Task 12 A4) */
    /* Task 12 A4: the counters are in every build; request 4 and 5 are the loop profile. */
#ifdef CT_A2   /* the normal build defines it since Task 16 (build.py) */
    enum { DIAG_REQUEST_MAX = 18 };  /* 16 to 18 (tabby-v1.6): the audio skip counters and the catch-up switch. tabby-v1.3: 12 / 13 = the worst lateness since the reset / since power-on; tabby-v1.6: 14 / 15 = the longest audio-interrupt gap (candidate 5 answered them with code 71: this limit was still 13) */
    /* Task 15 Step 4: 7 = the A2 page, 8 / 9 = A2 off / on (app/diag.h); Task 17: 10 = the F + G page */
#else
    enum { DIAG_REQUEST_MAX = 6 };
#endif
    if (cmd == 25 && n <= 1 && (!n || data[0] <= DIAG_REQUEST_MAX || data[0] == 11)) {   /* Task 11B: 3 = the screen page; Task 13: 6; 11 = the flash part page (every build) */
        /* Task 11: the timing counters (every build since Task 12 A4); data byte 1 resets them
         * first, 2 asks for the scan page, 3 the screen, 4 and 5 the loop profile, 6 (Task 13) the
         * pass budget page (app/diag.c). */
        *count = (unsigned)ct_diag_read(n ? data[0] : 0, out);
        return 0;
    }
    if (cmd == 24) {
        /* Task 06 (a): the Bluetooth settings that the device's BLE page used to edit.
         * n = 0 reads {flags, role}: flags bit 0 radio on, bit 1 Bluetooth audio, bit 2 MIDI
         * (always set), role 0 = DEVICE (peripheral), 1 = HOST (central). n = 2 writes them
         * (applied and saved by app/project.c as the page did). n = 1 with data[0] = 0x7f
         * forgets the BLE MIDI pairs. The clock source stays on SEQ page 5/7. */
        if (!n) { out[0] = (uint8_t)groove_settings_radio_flags(); out[1] = (uint8_t)groove_settings_role_value(); *count = 2; return 0; }
        /* Task 12 A3: both writes are saved to flash (settings, the BLE bond store). */
        if ((n == 2 || (n == 1 && data[0] == 0x7f)) && ct_transport_running()) return GROOVE_PROJECT_PLAYING;
        if (n == 2) return groove_settings_radio(data[0], data[1]) ? GROOVE_PROJECT_INVALID : 0;
        if (n == 1 && data[0] == 0x7f) { int fr = fm1_ble_forget_bonds(); return fr ? fr : 0; }
        return GROOVE_PROJECT_INVALID;
    }
    if (cmd == 23 && !n) {
        /* Song storage status (Task 03 d): free bytes, reclaimable bytes, state. */
        uint32_t free_bytes, reclaimable;
        unsigned st = song_storage_state();
        int sr = st == SONG_STORAGE_READY ? song_storage_status(&free_bytes, &reclaimable) : 1;
        put32(out, sr ? 0 : free_bytes); put32(out + 4, sr ? 0 : reclaimable);
        out[8] = (uint8_t)(st == SONG_STORAGE_OLD_DATA ? 2 : st == SONG_STORAGE_READY ? 0 : 1);
        struct song_status song; song_status_read(&song);
        out[9] = song.song; out[10] = song.playing; out[11] = song.row; out[12] = song.error;
        out[13] = (uint8_t)song.late; out[14] = (uint8_t)song.events;   /* Task 04 (9.11) */
        /* Task 06 (9.13): per-track state (bits 0-1 follow / launched / stopped, bits 2-3
         * the pending queue, bit 4 waiting) and the pattern row each track plays. */
        for (unsigned t = 0; t < 8; ++t) { out[15 + t] = song.track_state[t]; out[23 + t] = song.track_row[t]; }
        *count = 31; return 0;
    }
    if (cmd == 21 && !n) {
        out[0] = groove_tuning_capture && groove_tuning_apply ? 1 : 0;
        out[1] = GROOVE_PROJECT_TUNED_BYTES & 255;
        out[2] = GROOVE_PROJECT_TUNED_BYTES >> 8;
        put32(out + 3, GROOVE_SAMPLE_BYTES - 4096);   /* Task 11: = the song region, 462848 stock, 397312 probe */
        *count = 7; return 0;
    }
    if (cmd == 20 && !n) {
        put32(out, groove_master_state());
        *count = 4; return 0;
    }
    if (cmd == 19 && !n) {
        struct fm1_audio_stats stats; fm1_audio_stats_read(&stats);
        put32(out, stats.blocks); put32(out+4, stats.short_intervals);
        put32(out+8, stats.overruns); put32(out+12, stats.peak_ticks);
        *count = 16; return 0;
    }
    if (cmd == 18 && !n) {
        struct fm1_render_stats s; groove_audio_stats(&s);
        put32(out, s.render_ticks); put32(out+4, s.peak_ticks);
        put32(out+8, s.midi_ticks); put32(out+12, s.adapted);
        put32(out+16, s.overloads); put32(out+20, s.voice_capacity);
        put32(out+24, s.master_gain); put32(out+28, s.deadline_ticks);
        *count = 32; return 0;
    }
    if (cmd == 17 && !n) {
        struct fm1_engine_stats stats;
        fm1_engine_stats_read(&stats);
        put32(out, stats.submitted); put32(out + 4, stats.completed);
        put32(out + 8, stats.underruns); put32(out + 12, stats.midi_dropped);
        out[16] = (uint8_t)groove_samples_status(); /* always 0: no sample bank (Task 03 a) */
        out[17] = (uint8_t)groove_edit_recording();
        *count = 18; return 0;
    }
    /* Commands 11..16 (sample bank status/begin/write/finish/read/cancel) are gone with
     * the sampler (Task 03 a); they fall through to GROOVE_PROJECT_INVALID. */
    if (cmd == 0 && !n) {
        out[0] = 4;
        out[1] = GROOVE_PROJECT_SLOTS;
        out[2] = (uint8_t)groove_project_slot();
        out[3] = GROOVE_PROJECT_BYTES & 255;
        out[4] = GROOVE_PROJECT_BYTES >> 8;
        out[5] = (uint8_t)groove_clock_mode();
        for (unsigned t = 0; t < GROOVE_TRACKS; ++t)
            out[6 + t] = (uint8_t)groove_source_type(t);
        *count = 14;
        return 0;
    }
    if (cmd == 1 && (n == 2 || (n == 4 && (data[0] == 6 || data[0] == 9)))) {
        unsigned size = data[0] == 2 ? sizeof(struct groove_preset) : data[0] == 1 ? 156
                        : data[0] == 8 ? CT_SETTINGS_BYTES   /* Task 11 */
                        : data[0] == 3 ? GROOVE_PROJECT_TUNED_BYTES : data[0] == 5 ? SONG_RECORD_BYTES
                        : GROOVE_PROJECT_BYTES;
        unsigned target = data[1], block_id = n == 4 ? get16(data + 2) : 0;
        if (data[0] == 9) {
            /* Task 17: kind 9, download only: one block as it is stored, with its format in front (byte 0: 0 v1, 1 v2,
             * 2 v3; then the payload). Kind 6 stays as it was (a v2 payload, or refused for a clip the grid cannot hold):
             * the full backup, the .tabby export and the song editor's read use kind 9, so a v3 clip is never lost. */
            uint8_t *next = calloc(1, SONG_PAYLOAD_MAX + 1U);
            unsigned format = SONG_FORMAT_V2;
            if (!next) return GROOVE_PROJECT_MEMORY;
            r = song_block_read(data[1], block_id, next + 1, &size, &format);
            if (r) { free(next); return r > 0 ? GROOVE_PROJECT_EMPTY : r; }
            next[0] = (uint8_t)format; ++size;
            transfer_cancel(); transfer = next; transfer_size = size; transferred = 0;
            transfer_kind = 9; transfer_target = data[1] << 16 | block_id; transfer_writing = 0;
            out[0] = (uint8_t)size; out[1] = (uint8_t)(size >> 8); *count = 2;
            return 0;
        }
        if (data[0] == 6) {
            /* The live payload length is only known after reading the block. */
            uint8_t *next = calloc(1, SONG_PAYLOAD_MAX);
            unsigned format = SONG_FORMAT_V2;
            if (!next) return GROOVE_PROJECT_MEMORY;
            r = song_block_read(data[1], block_id, next, &size, &format);
            if (r) { free(next); return r > 0 ? GROOVE_PROJECT_EMPTY : r; }
            if (format == SONG_FORMAT_V1) size = song_payload_upgrade(next, size);   /* Task 05: downloads are v2 */
            if (format == SONG_FORMAT_V3) {
                /* Task 16 Goal 5: the download has no format byte (v2 and v3 payload lengths cannot be told apart), so a v3 clip is
                 * handed over as the v2 block when it is v2-shaped and refused when it is not (CLIP-V3-REVIEW.md, decision needed). */
                uint8_t *v2 = calloc(1, SONG_PAYLOAD_V2_MAX);
                int w = v2 ? clip_v3_to_v2(next, size, v2, SONG_PAYLOAD_V2_MAX) : -1;
                free(next);
                if (w < 0) { free(v2); return v2 ? GROOVE_PROJECT_INVALID : GROOVE_PROJECT_MEMORY; }
                next = v2; size = (unsigned)w;
            }
            transfer_cancel(); transfer = next; transfer_size = size; transferred = 0;
            transfer_kind = 6; transfer_target = data[1] << 16 | block_id; transfer_writing = 0;
            out[0] = (uint8_t)size; out[1] = (uint8_t)(size >> 8); *count = 2;
            return 0;
        }
        r = transfer_begin(data[0], target, size, 0);
        if (!r) {
            if (data[0] == 5) {
                /* The record image: 2624 bytes from flash, 0xFF after (as stored). */
                memset(transfer, 0xff, size);
                r = song_record_read(target, (struct song_record *)transfer);
                if (r > 0) r = GROOVE_PROJECT_EMPTY;
            }
            else if (data[0] == 8) r = groove_settings_export(transfer);   /* Task 11 */
            else
            r = data[0] == 2 ? groove_timbre_export(data[1], transfer, size)
                : data[0] == 1 ? groove_fm_copy(data[1], transfer, NULL)
                        : groove_project_export(transfer, size);
            if (r)
                transfer_cancel();
            else {
                out[0] = (uint8_t)size;
                out[1] = (uint8_t)(size >> 8);
                *count = 2;
            }
        }
    } else if (cmd == 2 && n == 3 && transfer && !transfer_writing) {
        unsigned at = get16(data), bytes = data[2];
        if (bytes && bytes <= 64 && at <= transfer_size && bytes <= transfer_size - at) {
            memcpy(out, transfer + at, bytes);
            *count = bytes;
            r = 0;
        }
    } else if (cmd == 3 && (n == 4 || (n == 6 && data[0] == 6)) && kind_writes_flash(data[0]) && ct_transport_running())
        r = GROOVE_PROJECT_PLAYING;   /* Task 12 A3: refused before a byte is uploaded */
    else if (cmd == 3 && n == 4)
        r = transfer_begin(data[0], data[1], get16(data + 2), 1);
    else if (cmd == 3 && n == 6 && data[0] == 6)
        r = transfer_begin(6, data[1] << 16 | get16(data + 2), get16(data + 4), 1);
    else if (cmd == 4 && n > 2 && n <= 66 && transfer && transfer_writing) {
        unsigned at = get16(data), bytes = n - 2;
        if (at == transferred && at <= transfer_size && bytes <= transfer_size - at) {
            memcpy(transfer + at, data + 2, bytes);
            transferred += bytes;
            r = 0;
        }
    } else if (cmd == 5 && n == 4 && transfer && transfer_writing && transferred == transfer_size &&
               kind_writes_flash(transfer_kind) && ct_transport_running()) {
        r = GROOVE_PROJECT_PLAYING;   /* Task 12 A3: the transport started during the upload; kept for a retry */
    } else if (cmd == 5 && n == 4 && transfer && transfer_writing && transferred == transfer_size) {
        if (get32(data) == ~groove_crc32(~0U, transfer, transfer_size)) {
            if (transfer_kind == 5) {
                /* An image whose magic is not FM1G (for example all 0xFF) deletes the song. */
                r = get32(transfer) == SONG_MAGIC_RECORD
                        ? song_record_write(transfer_target, (const struct song_record *)transfer)
                        : song_record_delete(transfer_target);
            } else if (transfer_kind == 6)
                r = song_block_append(transfer_target >> 16, transfer_target & 0xffffU, SONG_FORMAT_V2, transfer, transfer_size);
            else if (transfer_kind == 7)
                r = song_block_batch(transfer_target, transfer, transfer_size); /* all or nothing (9.6 v0.5) */
            else if (transfer_kind == 8)
                r = groove_settings_import(transfer, transfer_size);   /* Task 11: validated, then applied */
            else
            r = transfer_kind == 2 ? groove_timbre_import(transfer_target, transfer, transfer_size)
                : transfer_kind == 1 ? groove_fm_import(transfer_target, transfer)
                              : groove_project_import(transfer, transfer_size);
            if (!r)
                transfer_cancel();
        }
    } else if (cmd == 6 && !n) {
        transfer_cancel();
        r = 0;
    } else if (cmd == 7 && n == 1)
        r = groove_project_save_slot(data[0]);
    else if (cmd == 8 && n == 1)
        r = groove_project_load_slot(data[0]);
    else if (cmd == 9 && n == 1) {
        char name[13];
        r = groove_project_info(data[0], name);
        if (r >= 0) {
            memcpy(out, name, 12);
            *count = 12;
        }
    } else if (cmd == 10 && n == 12) {
        for (unsigned i = 0; i < n; ++i)
            if (data[i] < 32 || data[i] > 126)
                return GROOVE_PROJECT_INVALID;
        for (unsigned i = 0; i < n; ++i)
            groove_project_rename(i, (char)data[i]);
        r = 0;
    }
    return r;
}
/* Task 12 A4: the TRANSFER section of the loop profile; the body has several early returns. */
static void transfer_poll_body(void);
void groove_transfer_poll(void)
{
    ct_prof_enter(CT_PROF_TRANSFER);
    transfer_poll_body();
    ct_prof_leave();
}
static void transfer_poll_body(void)
{
    uint32_t now = fm1_millis();
    groove_remote_poll(now);   /* Task 16 */
    if (transfer && now - last_activity > 10000U)
        transfer_cancel();
    /* Retry each port independently. A blocked BLE reply never delays USB
     * notes or its transfer ACK. Cached retries also belong to that port. */
    for (unsigned p=0;p<3;++p) if (replies[p].pending) {
        int r=ct_midi_send_port(p,replies[p].reply,replies[p].reply_length);
        if (r!=-2 || now-replies[p].started>2000U) replies[p].pending=0;
    }
    unsigned n = incoming.length;
    if (!n) return;
    barrier();
    unsigned source=incoming.source;
    struct reply_cache *c=&replies[source];
    if (c->pending) return;
    if (c->request_length == n && !memcmp(c->request, incoming.bytes, n) && c->reply_length) {
        incoming.length = 0;
        c->started=now;
        if (source==session_source || !transfer) last_activity=now;
        c->pending=ct_midi_send_port(source,c->reply,c->reply_length)==-2;
        return;
    }
    /* Task 13 Step 1: a new request is the transfer's only long work (a flash read, a decode, a
     * 4 KB block copy). While the pass is already over its budget it waits for the next pass; the
     * mailbox stays full meanwhile, so the routing task keeps the bytes and a sender's retry is
     * dropped as before (the workbench retries on its own timeout, 10x longer than the wait). At
     * most CT_PASS_DEFER_MAX passes in a row, so a pass that is always late still answers.
     * MMC (0x7f) is a transport message and is never deferred. */
    static unsigned deferred_passes;
    if (incoming.bytes[1] != 0x7f && deferred_passes < CT_PASS_DEFER_MAX && ct_pass_over(0)) {
        ++deferred_passes; ct_pass_defer(CT_DEFER_TRANSFER);
        return;
    }
    deferred_passes = 0;
    /* Keep the last file reply across MMC, voice dumps and rejected frames.
     * These can arrive while the sender is retrying a lost chunk ACK. Hold
     * the incoming mailbox until validation has consumed all of its bytes. */
    const uint8_t *message = incoming.bytes;
    for (unsigned i = 1; i + 1 < n; ++i)
        if (message[i] >= 128)
            goto discard;
    if (message[1] == 0x7f) {
        unsigned code = message[4];
        barrier();
        incoming.length = 0;
        if (groove_midi_clock_accept(source, code == 1 ? 0xfc : 0xfa)) groove_screen_mmc(code);
        return;
    }
    if (message[1] == 0x43) {
        unsigned sum = 0;
        for (unsigned i = 6; i < 162; ++i)
            sum += message[i];
        if (!(sum & 127U)) {
            uint8_t patch[156];
            unsigned channel = message[2];
            memcpy(patch, message + 6, 155);
            patch[155] = 63;
            barrier();
            incoming.length = 0;
            for (unsigned track=0;track<GROOVE_TRACKS;++track)
                if (groove_track_role(track) != GROOVE_TRACK_OFF && channel == groove_midi_input_channel(track))
                    (void)groove_fm_import(track, patch);
            return;
        }
        goto discard;
    }
    if (n < 10 || message[5] >= 64)
        goto discard;
    unsigned sum = 0;
    for (unsigned i = 1; i + 1 < n; ++i)
        sum += message[i];
    if (sum & 127U)
        goto discard;
    uint8_t data[132], response[65];
    unsigned bits = 0, value = 0, bytes = 0;
    for (unsigned i = 8; i + 2 < n; ++i) {
        value |= (unsigned)message[i] << bits;
        bits += 7;
        if (bits >= 8) {
            if (bytes == sizeof data)
                goto discard;
            data[bytes++] = (uint8_t)value;
            value >>= 8;
            bits -= 8;
        }
    }
    if (value || bits >= 7)
        goto discard;
    if (transfer && source != session_source) {
        uint8_t busy[12]; memcpy(busy,message,8); busy[5]|=64;
        busy[8]=64-FM1_FLASH_BUSY; busy[9]=0; unsigned sum=0;
        for (unsigned i=1;i<10;++i) sum+=busy[i];
        busy[10]=(uint8_t)((0U-sum)&127U); busy[11]=0xf7;
        (void)ct_midi_send_port(source,busy,sizeof busy);
        goto discard;
    }
    memcpy(c->request, message, n);
    barrier();
    incoming.length = 0;
    c->request_length = n;
    c->reply_length = 0;
    unsigned count = 0;
    int r = command(c->request[5], data, bytes, response + 1, &count);
    if (!r && transfer) session_source = source;
    response[0] = (uint8_t)(r < 0 ? 64 - r : r);
    memcpy(c->reply, c->request, 8);
    c->reply[5] |= 64;
    unsigned at = 8;
    value = bits = 0;
    for (unsigned i = 0; i <= count; ++i) {
        value |= (unsigned)response[i] << bits;
        bits += 8;
        while (bits >= 7) {
            c->reply[at++] = value & 127U;
            value >>= 7;
            bits -= 7;
        }
    }
    if (bits)
        c->reply[at++] = value & 127U;
    sum = 0;
    for (unsigned i = 1; i < at; ++i)
        sum += c->reply[i];
    c->reply[at++] = (uint8_t)((0U - sum) & 127U);
    c->reply[at++] = 0xf7;
    c->reply_length = at;
    c->started = last_activity = now;
    c->pending = ct_midi_send_port(source,c->reply,c->reply_length)==-2;
    return;
discard:
    barrier();
    incoming.length = 0;
}
