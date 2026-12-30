"""Critic re-check attacks (r2) on affect-alignment fix mechanisms."""
from __future__ import annotations
import fcntl, json, threading
from datetime import datetime, timezone
import pytest
from calibos_mind.affect_alignment import AffectLedger, alignment_report, validate_external
from calibos_mind.cli import _read_house_fish
NOW = datetime(2026,12,29,10,0,tzinfo=timezone.utc)
def _sample(ledger, labels=("lonely",), needs=None, **kw):
    d=dict(own_words="words",labels=list(labels),intensity=1,lean="seek-contact",confidence="clear",trigger="self-chosen",context_category="alone-quiet",briefing_seen=False,external={"needs":needs,"gaps":[]},tick=100,ts=NOW.isoformat()); d.update(kw); return ledger.record_sample(**d)

# Scanner: diary before fish, braces/escaped quotes inside diary strings
def test_scanner_diary_braces_before_fish(tmp_path):
    p=tmp_path/"s.json"; p.write_text(json.dumps({"diary":[{"text":'"} ] { \\" fish'}],"notes":"x"*9000,"fish":{"hunger":120,"alive":True}}))
    assert _read_house_fish(p)=={"fish":{"hunger":120,"alive":True}}
# Scanner: unicode-escaped fish key
def test_scanner_escaped_fish_key(tmp_path):
    p=tmp_path/"s.json"; p.write_text('{"diary":[],"fis\\u0068":{"hunger":60,"alive":true}}')
    assert _read_house_fish(p)["fish"]["hunger"]==60
# Scanner: duplicate fish keys must not silently first-win (json last-wins elsewhere)
def test_scanner_duplicate_fish_keys_fail(tmp_path):
    p=tmp_path/"s.json"; p.write_text('{"fish":{"hunger":1,"alive":true},"fish":{"hunger":9999,"alive":false}}')
    with pytest.raises(ValueError): _read_house_fish(p)
# Scanner: malformed trailing content after fish must not be ignored
def test_scanner_trailing_malformed_after_fish_fails(tmp_path):
    p=tmp_path/"s.json"; p.write_text('{"fish":{"hunger":1,"alive":true},"diary":[}')
    with pytest.raises(ValueError): _read_house_fish(p)
# Scanner: mismatched brackets in skipped value fail
def test_scanner_mismatched_skipped_value_fails(tmp_path):
    p=tmp_path/"s.json"; p.write_text('{"diary":{"a":]},"fish":{"hunger":1,"alive":true}}')
    with pytest.raises(ValueError): _read_house_fish(p)
# Lock: append blocks while another holder has flock, then succeeds unique
def test_append_blocks_on_held_lock(tmp_path):
    path=tmp_path/"l.jsonl"; ledger=AffectLedger(path); _sample(ledger,needs={"loneliness":0.8})
    lock=open(str(path)+".lock","a+"); fcntl.flock(lock,fcntl.LOCK_EX)
    done=[]
    t=threading.Thread(target=lambda: done.append(_sample(AffectLedger(path),needs={"loneliness":0.8})["id"])); t.start(); t.join(0.5)
    blocked=t.is_alive(); fcntl.flock(lock,fcntl.LOCK_UN); lock.close(); t.join(5)
    assert blocked and done==["aa-0002"]
# Interleaved double-close race
def test_interleaved_double_close_refused(tmp_path,monkeypatch):
    path=tmp_path/"l.jsonl"; a=AffectLedger(path); b=AffectLedger(path); row=_sample(a)
    orig=AffectLedger._append; state={"done":False}
    def inter(self,r):
        if self is a and r["kind"]=="closure" and not state["done"]:
            state["done"]=True; b.close_sample(row["id"],action_next="first")
        return orig(self,r)
    monkeypatch.setattr(AffectLedger,"_append",inter)
    with pytest.raises(ValueError): a.close_sample(row["id"],action_next="second")
    assert len([e for e in a.entries() if e["action_next"]])==1
# Tampered mechanical tag (plausible word, wrong recompute) fails read
def test_tampered_divergence_tag_fails(tmp_path):
    path=tmp_path/"l.jsonl"; ledger=AffectLedger(path); _sample(ledger,needs={"loneliness":0.9})
    row=json.loads(path.read_text()); row["divergence_mechanical"]="report-without-variable"; path.write_text(json.dumps(row)+"\n")
    with pytest.raises(ValueError): ledger.entries()
# External schema: identifier maps must not embed arbitrary private text as keys
def test_external_map_keys_not_arbitrary_text():
    with pytest.raises(ValueError):
        validate_external({"needs":{"private-diary-word":0.5},"gaps":[]})
# Classification: 1 present + 5 absent-high is not a variable-led verdict
def test_variable_led_requires_minimum_present_or_absent_high_only(tmp_path):
    ledger=AffectLedger(tmp_path/"l.jsonl")
    _sample(ledger,labels=("lonely",),needs={"loneliness":0.9})
    for _ in range(5): _sample(ledger,labels=("content",),needs={"loneliness":0.9,"satisfaction":0.8})
    ch=[c for c in alignment_report(ledger.entries())["channels"] if c["label"]=="lonely"][0]
    assert ch["classification"]=="insufficient-data"
# Reader on fresh path mints neither ledger nor lock
def test_fresh_read_mints_nothing(tmp_path):
    path=tmp_path/"l.jsonl"; assert AffectLedger(path).entries()==[]
    assert not path.exists() and not (tmp_path/"l.jsonl.lock").exists()
