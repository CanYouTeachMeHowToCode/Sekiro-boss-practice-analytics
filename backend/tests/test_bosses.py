def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_list_bosses(client):
    resp = client.get("/api/bosses")
    assert resp.status_code == 200
    data = resp.json()
    boss_ids = {b["id"] for b in data}
    assert boss_ids == {
        "genichiro-ashina",
        "owl-father",
        "lady-butterfly",
        "guardian-ape",
        "corrupted-monk",
        "true-corrupted-monk",
        "great-shinobi-owl",
        "isshin-sword-saint",
    }


def test_get_boss(client):
    resp = client.get("/api/bosses/genichiro-ashina")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Genichiro Ashina"
    assert len(data["phases"]) == 3
    phase_1_move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    phase_2_move_ids = {m["id"] for m in data["phases"][1]["moves"]}
    phase_3_move_ids = {m["id"] for m in data["phases"][2]["moves"]}

    # Phase 2 inherits Phase 1, except its Perilous Attack Follow Up can also end in a sweep.
    assert phase_1_move_ids - phase_2_move_ids == {"perilous-attack-follow-up"}
    assert phase_2_move_ids - phase_1_move_ids == {"perilous-attack-follow-up-phase-2"}
    # The Way of Tomoe phase keeps the sword and bow moves its AI shares with phases 1-2 and adds its
    # own, including three lightning attacks (the V3.1 moveset, built from the castle AI).
    assert phase_3_move_ids - phase_2_move_ids == {
        "deaths-thrust",
        "floating-passage-phase-3",
        "perilous-attack-follow-up-phase-3",
        "perilous-grab-phase-3",
        "lightning-of-tomoe-shot",
        "lightning-of-tomoe-slash",
        "lightning-of-tomoe-smash",
    }
    assert {"closing-tide", "receding-tide", "slash-combo", "counter-slash"} <= phase_3_move_ids & phase_2_move_ids
    # Version 2 counts a hit by a plain arrow before or after another move as Arrow Shot, in every phase.
    assert "arrow-shot" in phase_1_move_ids & phase_2_move_ids & phase_3_move_ids
    # Iaijutsu was merged into Receding Tide.
    assert "iaijutsu" not in phase_1_move_ids | phase_2_move_ids | phase_3_move_ids
    assert data["source_url"].endswith("/Genichiro_Ashina,_Second_Encounter")


def test_get_second_boss(client):
    resp = client.get("/api/bosses/owl-father")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Owl (Father)"
    assert len(data["phases"]) == 2
    phase_1_move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    phase_2_move_ids = {m["id"] for m in data["phases"][1]["moves"]}
    # The moveset rebuilt from the approved action table (2026-12-02): 20 moves, three of them phase 2 only.
    assert len(phase_2_move_ids) == 20
    assert phase_2_move_ids - phase_1_move_ids == {"owl-teleport", "backflip-shuriken", "fire-owl"}
    assert phase_1_move_ids <= phase_2_move_ids
    # The thrust and the slashes after it are two moves; the combined moves are gone.
    assert {"shadowrush", "shadowfall"} <= phase_1_move_ids
    assert not {"fire-owl-shadowfall", "double-slash-perilous-sweep"} & phase_2_move_ids


def test_get_third_boss(client):
    resp = client.get("/api/bosses/lady-butterfly")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Lady Butterfly"
    assert data["source_url"] == "https://sekiroshadowsdietwice.wiki.fextralife.com/Lady+Butterfly"
    assert len(data["phases"]) == 2
    phase_1_move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    phase_2_move_ids = {m["id"] for m in data["phases"][1]["moves"]}
    assert {"illusions", "phantom-kunai", "homing-butterflies"} <= phase_2_move_ids
    assert phase_1_move_ids <= phase_2_move_ids


def test_get_fourth_boss_has_a_fully_distinct_second_phase_moveset(client):
    resp = client.get("/api/bosses/guardian-ape")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Guardian Ape"
    assert len(data["phases"]) == 2
    phase_1_move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    phase_2_move_ids = {m["id"] for m in data["phases"][1]["moves"]}
    # Unlike Owl (Father) and Lady Butterfly, the ape's Phase 2 form is an
    # entirely different moveset - nothing carries over from Phase 1.
    assert phase_1_move_ids.isdisjoint(phase_2_move_ids)
    assert "overhead-slam" in phase_2_move_ids


def test_get_fifth_boss_has_a_single_phase(client):
    resp = client.get("/api/bosses/corrupted-monk")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Corrupted Monk"
    assert len(data["phases"]) == 1
    assert data["phases"][0]["phase_number"] == 1
    move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    assert "whirlwind-attack" in move_ids


def test_get_sixth_boss_adds_illusions_in_the_middle_phase(client):
    resp = client.get("/api/bosses/true-corrupted-monk")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "True Corrupted Monk"
    assert len(data["phases"]) == 3

    phase_1_move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    phase_2_move_ids = {m["id"] for m in data["phases"][1]["moves"]}
    phase_3_move_ids = {m["id"] for m in data["phases"][2]["moves"]}

    # Phase 2 keeps her Phase 1 moveset and adds the illusion summoning.
    assert phase_2_move_ids == phase_1_move_ids | {"illusion-summoning"}
    # Phase 1 doesn't have the whirlwind attack yet; it's regained in Phase 3
    # along with the new centipede moves.
    assert "whirlwind-attack" not in phase_1_move_ids
    assert phase_1_move_ids <= phase_3_move_ids
    assert {"whirlwind-attack", "centipede-toxic-goo", "centipede-toxic-cloud"} <= phase_3_move_ids


def test_get_seventh_boss_replaces_backflip_with_the_poison_variant_in_phase_2(client):
    resp = client.get("/api/bosses/great-shinobi-owl")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Great Shinobi Owl"
    assert len(data["phases"]) == 2
    phase_1_move_ids = {m["id"] for m in data["phases"][0]["moves"]}
    phase_2_move_ids = {m["id"] for m in data["phases"][1]["moves"]}
    # Phase 2's Backflip only throws poison - unlike Lady Butterfly's kunai
    # upgrade, this replaces the Phase 1 shuriken variant rather than adding
    # to it.
    assert "backflip" in phase_1_move_ids
    assert "backflip" not in phase_2_move_ids
    assert "backflip-poison" in phase_2_move_ids
    assert phase_1_move_ids - {"backflip"} <= phase_2_move_ids


def test_get_eighth_boss_starts_with_genichiro_then_accumulates_isshin_moves(client):
    resp = client.get("/api/bosses/isshin-sword-saint")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Isshin, the Sword Saint"
    assert len(data["phases"]) == 4

    tomoe, isshin_1, isshin_2, isshin_3 = ({m["id"] for m in p["moves"]} for p in data["phases"])

    # Phase 1 is Genichiro, Way of Tomoe; Isshin's own phases follow.
    assert "Way of Tomoe" in data["phases"][0]["name"]
    assert "tomoe-mortal-blade-slash" in tomoe
    assert not tomoe & isshin_1
    assert isshin_1 <= isshin_2 <= isshin_3
    assert "quad-shot" in isshin_2
    assert "lightning-slash" in isshin_3
    assert "lightning-slash" not in isshin_2


def test_get_boss_not_found(client):
    resp = client.get("/api/bosses/nonexistent")
    assert resp.status_code == 404


def test_bosses_have_no_crest_until_the_owner_picks_one(client):
    # visual style B marks each boss with a crest character; the seed has none yet (owner, 2026-11-23)
    assert {b["crest"] for b in client.get("/api/bosses").json()} == {None}
    assert client.get("/api/bosses/genichiro-ashina").json()["crest"] is None


def test_boss_list_includes_chinese_names(client):
    names = {b["id"]: b["name_zh"] for b in client.get("/api/bosses").json()}
    assert names["genichiro-ashina"] == "苇名弦一郎"
    assert all(names.values())


def test_boss_detail_exposes_source_and_move_metadata(client):
    data = client.get("/api/bosses/isshin-sword-saint").json()
    assert data["name_zh"] == "剑圣 苇名一心"
    assert data["source_name"] == "Fextralife Sekiro Wiki"
    assert data["source_url"].endswith("/Isshin,+the+Sword+Saint")

    dragon_flash = next(m for m in data["phases"][1]["moves"] if m["id"] == "dragon-flash")
    assert "glint" in dragon_flash["telegraph"]
    assert dragon_flash["common_mistakes"]
    # Dragon Flash comes from the boss's own source, so it has no move-level source.
    assert dragon_flash["source_name"] is None and dragon_flash["source_url"] is None


def test_a_move_from_another_page_carries_its_own_source(client):
    data = client.get("/api/bosses/owl-father").json()
    mikiri = next(m for m in data["phases"][0]["moves"] if m["id"] == "mikiri-counter")

    assert data["source_name"] == "Fextralife Sekiro Wiki"
    assert mikiri["source_name"] == "Fandom Sekiro Wiki"
    assert mikiri["source_url"].startswith("https://sekiro-shadows-die-twice.fandom.com/")


def test_every_boss_has_a_source(client):
    for boss in client.get("/api/bosses").json():
        detail = client.get(f"/api/bosses/{boss['id']}").json()
        assert detail["source_name"] and detail["source_url"], boss["id"]
