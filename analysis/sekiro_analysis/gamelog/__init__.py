"""Analysis of the companion app's game-state logs (V4 M5, companion/plan.md): castle Genichiro's every move occurrence,
Wolf's failures and the move behind each, from what the game's memory says instead of the video.

fights.analyze(path) is the worker's entry point. Only the standard library is needed, and no data folder: the tables
in tables/ are identifiers and timings copied from the owner-approved research files (CLAUDE.md section 22 allows
derived metadata), and the backend's tests check that they equal research/ground_truth.
"""
# log-v1: the analysis frozen at cbb688c and measured in step 3 of the companion plan (2026-11-30), and the bosses and
# patches added to it since. log-v2 (2026-12-19): with M8's per-hit responses (dev 6bb2761); of what the site keeps, only
# Wolf's own item costs differ, no failure any more (the sugar's halving of his HP was a "move unsure" failure)
VERSION = "log-v2"
