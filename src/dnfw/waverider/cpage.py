"""Compile Waverider's C page renderer (`csrc/waverider/page.c`) for `coldfire.compose`.

One subject: the generated header and the source in, the linked bytes out. The
header (`wr_gen.h`: the control table and the wave spans) is written beside a
temporary copy of nothing else; `page.c` is compiled from the repository.

Only `scripts/gen_waverider_code.py` (and the test that replays it) need this and the
m68k GCC it drives; applying the mod reads the committed bytes.
"""

from __future__ import annotations

import pathlib
import tempfile

from ..patch import cbuild

SOURCE = pathlib.Path(__file__).resolve().parents[3] / "csrc" / "waverider" / "page.c"
ENTRY = "wr_page_draw"
POLL = "wr_poll"                        # the UI loop's redraw test (coldfire.POLL_SITE)
OVERLAY = "wr_cell"                     # after each stock cell widget: parameter slides' marks
# v0.14: the sample link (csrc/sampler), linked into the same chunk
LINK_SOURCES = [SOURCE.parents[1] / "sampler" / "link.c", SOURCE.parents[1] / "sampler" / "hooks.S",
                SOURCE.parents[1] / "sidecar" / "bridge.c",
                SOURCE.parents[1] / "sidecar" / "wire.c",
                SOURCE.parents[1] / "sidecar" / "sound.c",
                SOURCE.parents[1] / "sidecar" / "ui.c",
                SOURCE.parents[1] / "sidecar" / "ui_page.c",
                SOURCE.parents[1] / "sidecar" / "catalog.c",
                SOURCE.parents[1] / "sidecar" / "load.c",
                SOURCE.parents[1] / "sidecar" / "select.c",
                SOURCE.parents[1] / "sidecar" / "machlist.c",
                SOURCE.parents[1] / "sidecar" / "usb.c",
                SOURCE.parents[1] / "sidecar" / "hooks.S",
                SOURCE.parents[1] / "sampler" / "smp_page.c", SOURCE.parents[1] / "sampler" / "rec.c",
                SOURCE.parents[1] / "sampler" / "fmt.c", SOURCE.parent / "md_page.c",
                SOURCE.parents[1] / "sampler" / "slice.c",
                SOURCE.parents[1] / "sampler" / "lib.c",
                SOURCE.parents[1] / "sampler" / "pools.c",          # v0.38: per-project pools
                SOURCE.parents[1] / "sampler" / "erase.c",          # v0.39: ERASE MOD DATA
                SOURCE.parents[1] / "sampler" / "rectrig.c",        # v0.41: REC trigs, buffers, QREC/QPLAY
                SOURCE.parents[1] / "sampler" / "tune.c",           # v0.61: microtuning
                SOURCE.parents[1] / "sampler" / "msicon.c",         # v0.68: MACHINE SEL icons
                SOURCE.parents[1] / "sampler" / "perf.c",           # v0.69: PERFORM
                SOURCE.parents[1] / "sampler" / "guard.c",          # v0.69: the guardrail
                SOURCE.parents[1] / "jump" / "jump.c", SOURCE.parents[1] / "jump" / "hooks.S",   # DIRECT JUMP
                SOURCE.parents[1] / "slides" / "slide.c", SOURCE.parents[1] / "slides" / "hooks.S"]   # parameter slides
LINK_ENTRIES = ["ms_icon_hook", "ms_label_hook", "pf_ui", "pf_sel", "pf_col", "pf_mute", "pf_opens", "pf_frames", "pf_writes", "pf_reads", "pf_bad", "pf_owner", "pf", "pf_set", "pf_tab", "pf_tsel", "pf_dbg", "pf_poll", "pf_publish", "pf_apply", "pf_mark", "gr_refused", "gr_total", "gr_kit_total", "gr_allowed", "vc_track_voices", "vc_cfg_seen", "vc_one_voice", "smp_rx_hook", "smp_lfo_hook", "smp_lfo_fix", "smp_bank_live", "smp_bank_count", "smp_bank_blocked", "smp_lp_bank", "smp_row_step", "smp_word_row", "smp_row_word", "smp_name", "smp_discard", "smp_set_samp_word", "smp_samp_word", "kb_rec_hook", "smp_hi", "smp_walk", "smp_booted", "smp_key", "smp_cmds", "smp_quant_hook", "smp_tdm_hook", "smp_tdm_sent", "smp_tdm_heard", "smp_retries", "smp_saved", "smp_boot", "smp_save_recording", "smp_save_mark", "smp_load", "smp_lstate", "smp_ui_pop", "wr_screen", "rec_combo", "wr_lfo_mask", "rec_overlay", "rec_src", "rec_dest", "smp_ram", "rec_phase", "trim_slot", "trim_n", "trim_s", "trim_e", "nm_cur", "nm_text", "slc_state", "slc_page_seen", "smp_analyse", "smp_analysis", "smp_onsets", "smp_slices_set", "smp_slices_get", "slc_keynotes", "slc_nfr", "slc_sl", "slc_ns", "slc_cur", "slc_grid_n", "smp_pos", "smp_pos_at", "smp_periods", "smp_mod_apply", "smp_dir_ok", "smp_meta_ok", "smp_lst_open", "smp_fb_open", "smp_fb_folder", "smp_fb_cur", "rec_pv_on", "smp_func_held", "smp_question_up", "sn_opens", "sn_results", "sn_up", "smp_machine_commit", "smp_fb_store", "smp_lib_refresh", "smp_lib_pending", "smp_lp_queued", "smp_lib_load", "smp_lib_slot_of", "smp_lib_preview", "smp_lib_preview_stop", "smp_fb_rowtext", "smp_mq_off", "smp_fb_mcur", "smp_lp_done", "smp_lp_full", "smp_lib_state", "smp_lib_writes", "smp_held_lo", "smp_held_hi", "smp_knob_d", "smp_knob_at", "smp_dsp_load", "smp_load_peak", "smp_load_seen", "smp_load_at", "rec_state", "rec_heard", "slc_kb_c", "slc_alloc_n", "smp_tables", "smp_pv_state", "trim_zoom", "trim_head_x", "sl_ui_table_now", "smp_push_slot", "sl_rec_knob", "sl_rec_held", "sl_rec_table", "rec_view", "rec_rlen", "rec_link", "rec_room", "as_done", "rec_saved_slot", "rec_rstrt", "rec_thres", "rec_src", "rec_chan", "sl_rec_page", "smp_rec_place", "smp_slot_empty", "smp_pl_dirp", "rec_combo", "rec_overlay", "rt_on", "rt_play", "rt_rplace", "rt_rbytes", "rt_pend", "rt_cur", "rt_manual", "rt_qrec", "rt_qplay", "rt_pos", "rt_steps", "rt_nx_place", "rt_nx_room", "rt_nx_need", "rt_w", "rt_gen", "q_gen", "q_fire", "q_cancel", "rt_fired", "rt_refused", "rt_swaps", "rt_qfired", "rt_why", "rt_trig", "rt_cur_end", "rt_bounce_samp", "rt_is_bounce", "rt_buf_of", "rt_trig_get", "rt_trig_toggle", "rt_rearm", "rt_count", "rt_take_handover", "rt_regions", "rt_rsteps", "rt_last_step", "rt_used", "rt_fired_at", "rt_fired_trk", "rt_why_trk", "rt_last_key", "rt_late", "bn_page", "bn_yes_at", "bn_active", "bn_led_walk", "bn_led_poll", "bn_led_claims", "bn_open", "bn_save", "bn_pages", "bn_said_at", "bn_said_n", "bn_nothing_at", "rt_frame", "rt_poll", "rt_cut", "smp_rt_sent", "rec_rt_take", "rt_q_set", "rt_q_waiting", "rt_knob", "rt_state", "rt_arm", "rt_req", "bn_sub", "rt_flex_req", "rt_req_waiting", "rt_buf_value", "rt_buf_code", "rt_samp_buf", "smp_samp_direct", "rec_gain", "sl_knob_push", "rt_clear", "bn_clear_ask", "bn_cleared", "bn_cleared_at", "fx_get", "fx_set", "fx_valid", "ms_frame", "ms_mask", "ms_frames", "ms_playing_mask", "ms_play_force", "rt_mute_knob", "bn_mute", "rec_peak", "rec_mon", "rec_sent_chan", "slc_view0", "slc_fv_n", "slc_fv_lo", "slc_fv_hi", "slc_fine_views", "slc_live_sends", "slc_grid_jumps", "smp_save_keep", "kh_on", "kh_close", "kh_set", "slc_follows", "slc_snaps", "smp_fine_reads", "smp_frames_read", "tn_retune", "tn_poll", "tn_pop", "tn_draw", "tn_kb_draw", "tn_kb_up", "tn_visible", "tn_set", "tn_offset", "tn_publish", "tn_cur", "tn_root", "tn_mask", "tn_ui", "tn_user", "tn_snap", "tn_sel", "tn_frames", "tn_writes", "tn_reads", "tn_bad", "tn_owner", "tn_opens", "tn_note", "tn_from", 
                # DIRECT JUMP (csrc/jump, docs/jump.md)
                "jmp_cue", "jmp_tick", "jmp_arm", "jmp_switch", "jmp_tracks", "jmp_key", "jmp_poll",
                "jmp_on", "jmp_armed", "jmp_pending", "jmp_count", "jmp_last", "jmp_loaded", "jmp_dirty",
                "jmp_reads", "jmp_writes", "jmp_to", "jmp_from",
                # v0.38: per-project pools (pools.c, hooks.S)
                "smp_pj_begin_hook", "smp_pj_loaded_hook", "smp_pj_end_hook", "smp_pj_new_hook", "smp_pj_begins", "smp_pj_ends", "smp_pj_loads", "smp_pj_news", "smp_pj_slot", "smp_pj_newslot", "smp_pj_last", "smp_blank_req", "smp_blank_sent", "smp_pl_on", "smp_pl_owner", "smp_pl_state", "smp_pl_writes", "smp_pl_switches", "smp_pl_lists_written", "smp_pl_events", "smp_pl_src", "smp_pl_boot_case", "smp_pl_gen", "smp_pl_skipped", "smp_pl_mismatch", "smp_discard", "smp_rename",
                 # v0.38: the count to the DSP after a live add (link.c K_HEAD)
                 "smp_heads", "smp_head_due", "smp_head_min", "smp_count_cover",
                 # v0.39: ERASE MOD DATA (erase.c)
                 "smp_er_lock", "smp_er_req", "smp_er_state", "smp_er_err", "smp_er_sector", "smp_er_value",
                 "smp_er_done", "smp_er_total", "smp_er_trims", "smp_er_reads", "smp_er_checks", "smp_er_nchecks",
                 "smp_er_job", "smp_er_start", "smp_er_poll", "smp_fb_menu",
                 "smp_er_retries", "smp_er_waits", "smp_er_resume",   # v0.41
                 # v0.40: the slice menus' wait, LINKED points, the playhead's redraw (gate: slice, samplist)
                 "slc_pop", "slc_poll", "slc_stock_asked", "slc_fails", "slc_linked", "smp_norm_state",
                 "smp_pl_quiesce", "smp_analysis_slot", "smp_slot_frames", "wr_draws", "smp_pos_in", "smp_playhead",
                 # v0.40: folders inside folders (lib.c, smp_page.c)
                 "smp_lib_fpar", "smp_fb_titletext", "smp_fb_delete"]
# parameter slides (csrc/slides, dnfw.slides): the hooks and the state the checks read
SLIDE_ENTRIES = ["sl_ui_table", "sl_cell", "sl_knob", "sl_screen", "sl_page_up", "sl_page_seen", "sl_pre_hook", "sl_pre", "sl_apply", "sl_smooth", "sl_build", "sl_clear", "sl_load", "sl_save",
                 "sl_lock_get", "sl_lock_set", "sl_v", "sl_cap", "sl_started", "sl_nxt_last", "sl_ticks"]
LINK_ENTRIES = LINK_ENTRIES + SLIDE_ENTRIES
LINK_ENTRIES += ["sc_capture", "sc_pop", "sc_encode", "sc_usb_try", "sc_overflows", "sc_queued", "sc_exported"]
LINK_ENTRIES += ["sc_set_link", "sc_rx", "sc_midi_wait", "sc_midi_poll", "sc_midi_poll_hook", "sc_sent", "sc_retries"]
LINK_ENTRIES += ["sc_sound_ui_identity", "sc_sound_identity", "sc_sound_store", "sc_id_ok"]
LINK_ENTRIES += ["sc_ui_want", "sc_ui_publish", "sc_ui_view", "sc_ui_request", "sc_ui_receive", "sc_ui_session"]
LINK_ENTRIES += ["sc_ui_want_context"]
LINK_ENTRIES += ["sc_ui_follow", "sc_ui_generic", "sc_ui_label", "sc_ui_page", "sc_ui_page_count"]
LINK_ENTRIES += ["sc_catalog_open", "sc_catalog_publish", "sc_catalog_view", "sc_catalog_session", "sc_catalog_request", "sc_catalog_receive"]
LINK_ENTRIES += ["sc_load_start", "sc_load_cancel", "sc_load_state", "sc_load_session", "sc_load_request", "sc_load_receive"]

LINK_ENTRIES += ["sc_select", "sc_select_apply", "sc_select_poll", "sc_edit_mask"]
LINK_ENTRIES += ["sc_ui_sound_view", "sc_pick_seen", "sc_pick_visible", "sc_pick_target", "sc_pick_close", "sc_pick_poll", "sc_pick_pop", "sc_pick_draw", "wr_screen_obj"]
LINK_ENTRIES += ["sc_list_types", "sc_list_types_hook", "sc_list_name", "sc_list_current", "sc_list_label"]

def available() -> bool:
    return cbuild.available()


def compile_page(header: str, *, base: int) -> tuple[bytes, dict[str, int], int]:
    """-> (image, symbols, bss) of page.c linked at BASE, with HEADER as wr_gen.h."""
    with tempfile.TemporaryDirectory(prefix="wr_gen_", dir=SOURCE.parent) as tmp:
        (pathlib.Path(tmp) / "wr_gen.h").write_bytes(header.encode())
        from ..sampler import machines as SM
        from . import dsp
        defines = {"SMP_MIRROR": hex(SM.MIRROR), "SMP_MIRROR_BYTES": hex(SM.MIRROR_BYTES),
                   "SMP_POOL_DDR": hex(dsp.SMP_POOL_DDR), "LINK_SEED": hex(SM.LINK_SEED),
                   "POOL_MAGIC": hex(SM.POOL_MAGIC) + "u", "NAMES_OFFSET": SM.NAMES_OFFSET,
                   "NAME_BYTES": SM.NAME_BYTES, "DATA_OFFSET": hex(SM.DATA_OFFSET),
                   "POOL_SLOTS": SM.POOL_SLOTS}
        for name in ("POOL_BYTES", "REC_OFFSET", "REC_END", "RAM_PROVEN", "SLICE_AREA", "TABLE_AREA", "TABLE_ROOM", "TABLE_READY", "TABLE_MAGIC", "TABLE_LOAD", "CMD_OFFSET", "STATUS_MAGIC", "TDM_TAG",
                     "RX_MAGIC", "TX_MAGIC", "POS_MAGIC", "POS_NONE", "POS_ONE", "META_PTR", "META_PTR_MAGIC", "META_MAGIC", "META_FOLDERS",
                     "META_FOLDER_BYTES", "META_SLOT_BYTES", "META_NAME_BYTES", "META_BYTES", "LIBID_OFFSET",
                     "BANK_AREA", "BANK_PAGE", "BANK_MAGIC", "BANK_META", "BANK_SLICES", "BANK_RAM"):      # v0.16; v0.25 POS; v0.65 banks
            defines[name] = hex(getattr(SM, name)) + "u"
        for name in ("REC_FIRST", "REC_SLOTS", "REC_SLOT_SHIFT", "CMD_SEND", "CMD_VERIFY", "CMD_PROBE", "CMD_PREVIEW", "CMD_SCAN",
                     "RX_WORDS", "TX_WORDS", "CMD_WORDS",
                     "BUF_N", "BUF_HALVES", "BUF_ENTRY", "BUF_DIR", "BUF_SLOT0", "BOUNCE_TYPE", "BANK_N"):   # v0.44 BOUNCE; v0.65
            defines[name] = int(getattr(SM, name))
        import os
        if os.environ.get("DNFW_SMP_STORE_TEST"):
            # an emulator-only build: the +Drive region inside the emulator's 15 MB device
            # (never shipped: scripts/gen_waverider_code.py refuses to write it)
            sector, floor = os.environ["DNFW_SMP_STORE_TEST"].split(",")
            defines.update({"STORE_SECTOR": sector + "u", "STORE_FLOOR": floor + "u"})
        from ..sidecar import full_fix
        alias = pathlib.Path(tmp) / 'sidecar_transport_bindings.S'
        alias.write_text(full_fix.bindings())
        sources = [SOURCE, *LINK_SOURCES]
        for name in ('usb.c', 'wire.c'):
            sources.remove(SOURCE.parents[1] / 'sidecar' / name)
        sources.append(alias)
        defines['DNFW_SC_DYNAMIC_INPUT'] = 1
        linked = cbuild.build(sources, base=base,
                              entries=[ENTRY, POLL, OVERLAY, *LINK_ENTRIES],
                              include=[pathlib.Path(tmp)], defines=defines)
    # libgcc's 64-bit helpers use instructions the ColdFire lacks (an illegal-instruction
    # exception on the instrument, found in the emulator in v0.16): none may be linked
    wide = sorted(n for n in linked.symbols if n.endswith("di3") or n.endswith("di4"))
    if wide:
        raise RuntimeError(f"the page renderer links libgcc's 64-bit helpers {wide}: use 32-bit arithmetic")
    return linked.image, linked.symbols, linked.bss
