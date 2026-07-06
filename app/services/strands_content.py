"""Curated theme packs for Strands — the daily reading-themed word hunt.

Each pack is hand-authored so every puzzle teaches a little literature:

    theme    — the title shown at the top ("Today's Theme")
    spangram — the special word that spans the whole board and ties the theme
               together. Placed first, edge-to-edge. Must be >= 6 letters.
    words    — the other hidden theme words (letters only, 4-9 chars).
    why      — one line explaining how the spangram connects every other word;
               revealed when the spangram is found.

Design rules that keep the generator happy and the board elegant (6x8 = 48
cells):
  * total letters (spangram + words) should sit around 30-44 so a handful of
    filler letters remain — never so many the board turns into pure noise.
  * keep words <= 9 letters so they snake cleanly.
  * the spangram is thematic, not just any long word — it's the "aha".

Add packs freely; the generator picks one per day deterministically and simply
skips any pack it (rarely) can't place, so a new pack can never break a day.
"""

THEME_PACKS = [
    {
        'theme': 'Magical Schools',
        'spangram': 'HOGWARTS',
        'words': ['WIZARD', 'POTION', 'WAND', 'SPELL', 'SORCERY'],
        'why': 'Hogwarts is fiction’s most famous school of magic — the natural home for every wand, spell and potion here.',
    },
    {
        'theme': 'Greek Mythology',
        'spangram': 'OLYMPUS',
        'words': ['ZEUS', 'HERA', 'ARES', 'ATHENA', 'APOLLO'],
        'why': 'Mount Olympus is the cloud-wreathed home of these Olympian gods.',
    },
    {
        'theme': 'Famous Detectives',
        'spangram': 'DETECTIVE',
        'words': ['HOLMES', 'POIROT', 'MARPLE', 'MORSE', 'WIMSEY'],
        'why': 'Each is a celebrated fictional detective who cracks impossible cases.',
    },
    {
        'theme': 'The Bard’s Stage',
        'spangram': 'SHAKESPEARE',
        'words': ['HAMLET', 'MACBETH', 'OTHELLO', 'ROMEO', 'JULIET'],
        'why': 'Every one of these characters sprang from the pen of William Shakespeare.',
    },
    {
        'theme': 'Fantasy Realms',
        'spangram': 'FANTASY',
        'words': ['NARNIA', 'MORDOR', 'SHIRE', 'GONDOR', 'WESTEROS'],
        'why': 'Each is an unforgettable realm dreamed up in fantasy literature.',
    },
    {
        'theme': 'Classic Authors',
        'spangram': 'NOVELISTS',
        'words': ['AUSTEN', 'DICKENS', 'TOLSTOY', 'ORWELL', 'TWAIN'],
        'why': 'All five are classic novelists whose books line every library shelf.',
    },
    {
        'theme': 'Book Genres',
        'spangram': 'CATEGORIES',
        'words': ['MYSTERY', 'FANTASY', 'ROMANCE', 'HORROR', 'POETRY'],
        'why': 'Browse any library and you’ll sort its books into categories exactly like these.',
    },
    {
        'theme': 'Science Fiction',
        'spangram': 'STARSHIPS',
        'words': ['ROBOT', 'ALIEN', 'GALAXY', 'ANDROID', 'LASER'],
        'why': 'Robots, aliens and starships crossing the galaxy are the furniture of science fiction.',
    },
    {
        'theme': 'Fairy Tales',
        'spangram': 'FAIRYTALE',
        'words': ['RAPUNZEL', 'ALADDIN', 'GRETEL', 'CINDERELLA'],
        'why': 'Each is a classic fairy tale handed down through the ages.',
    },
    {
        'theme': 'The Poet’s Craft',
        'spangram': 'METAPHOR',
        'words': ['SONNET', 'STANZA', 'RHYME', 'HAIKU', 'VERSE'],
        'why': 'Sonnets, stanzas and the well-turned metaphor are the poet’s stock-in-trade.',
    },
    {
        'theme': 'In the Library',
        'spangram': 'LIBRARIAN',
        'words': ['SHELF', 'BORROW', 'CATALOG', 'QUIET', 'READING'],
        'why': 'The librarian keeps the shelves, the catalogue and the quiet reading in order.',
    },
    {
        'theme': 'Mystery Novels',
        'spangram': 'WHODUNIT',
        'words': ['MURDER', 'SUSPECT', 'ALIBI', 'MOTIVE', 'CLUE'],
        'why': 'A good whodunit needs a murder, a suspect, a motive and a trail of clues.',
    },
    {
        'theme': 'Children’s Classics',
        'spangram': 'STORYBOOK',
        'words': ['MATILDA', 'MOWGLI', 'HEIDI', 'BABAR'],
        'why': 'Each hero leaps from the pages of a beloved children’s storybook.',
    },
    {
        'theme': 'Nobel Laureates',
        'spangram': 'LAUREATE',
        'words': ['HEMINGWAY', 'MORRISON', 'TAGORE', 'CAMUS'],
        'why': 'Each writer is a Nobel laureate in Literature.',
    },
    {
        'theme': 'Indian Voices',
        'spangram': 'STORYTELLER',
        'words': ['TAGORE', 'NARAYAN', 'RUSHDIE', 'ROY'],
        'why': 'Each is a celebrated storyteller who shaped Indian literature in English and beyond.',
    },
    {
        'theme': 'Epic Heroes',
        'spangram': 'ODYSSEY',
        'words': ['ACHILLES', 'HECTOR', 'PARIS', 'AENEAS'],
        'why': 'These heroes march through the epics — none longer or more storied than the Odyssey.',
    },
]
