"""Exact project data for the public Windows package. No recursive asset collection."""

REPLAY_FILES = (
    'auto_strips.jsonl', 'banners.jsonl', 'cues.jsonl', 'extract_log.json', 'frames.jsonl',
    'games.json', 'pairs.jsonl', 'panels.jsonl', 'sources.json', 'turns.jsonl', 'unverified_strips.jsonl',
)
ASSETS = (
    'pvp/bag_items.json',
    'LICENSE', 'data/roster/名单.csv', 'data/roster/expansion.json', 'data/roster/supplement.json', 'data/rules/draft/peak_pool.json',
    *('liveboard/web/' + file for file in (
        'index.html', 'app.js', 'mark.svg', 'model.js', 'style.css', 'vision.js')),
    *('data/roster/ranked120/' + file for file in (
        'combat.json', 'effect_refs.json', 'facts.json', 'summary.json', 'trial.json', '双榜资料核对.html')),
    *('replays/' + file for file in (
        'review.json', 'viewer.html.in', '圣皇出招.json', '实机对照.json',
        '观察名单.json', '逐回合实战.json', '逐回合核对.html')),
    *(folder + file for folder in ('replays/', 'replays/holdout/') for file in REPLAY_FILES),
)
