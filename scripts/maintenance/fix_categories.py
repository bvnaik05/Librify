"""
One-time script: re-classify all books using Open Library subject data.
Run with: python fix_categories.py
"""
import sqlite3, urllib.request, json, time, re, sys

DB = 'librify.db'

# Priority-ordered rules: first match wins.
# Each rule is (category_name, [keyword_phrases]).
# Phrases are matched against the joined subject list (lowercased).
# Authors whose works belong in Indian Literature
INDIAN_AUTHORS = {
    'rabindranath tagore', 'premchand', 'munshi premchand', 'mulk raj anand',
    'r.k. narayan', 'rasipuram krishnaswami narayan', 'arundhati roy',
    'amitav ghosh', 'salman rushdie', 'vikram seth', 'chetan bhagat',
    'devdutt pattanaik', 'bankim chandra chattopadhyay', 'sarat chandra chattopadhyay',
}

# Subjects that clearly indicate non-fiction categories regardless of publication year.
# Each entry: (category, [phrases_that_must_appear_in_subject_text])
NONFICTION_SIGNALS = [
    ('Technology',  ['computer science', 'programming', 'software engineering',
                     'machine learning', 'artificial intelligence', 'data science',
                     'electronics', 'information technology', 'computer programming']),
    ('Science',     ['popular science', 'cosmology', 'astrophysics', 'neuroscience',
                     'natural history', 'quantum physics', 'evolutionary biology',
                     'cell biology', 'cancer research', 'geology',
                     # single strong keywords (not in fiction titles)
                     'physics', 'biology', 'chemistry', 'astronomy', 'mathematics']),
    ('Biography',   ['biography & autobiography', 'biography and autobiography',
                     'autobiography', 'personal memoirs', 'composers -- biography',
                     'musicians -- biography', 'novelists -- biography',
                     'autobiography -- general']),
    ('History',     ['world history', 'ancient history', 'medieval history',
                     'military history -- general', 'history -- general',
                     'history, general', 'world factbook', 'political science']),
    ('Philosophy',  ['philosophy -- general', 'ethics -- general', 'stoic philosophy',
                     'self-help', 'personal development', 'habit breaking',
                     'behavior modification', 'mindfulness', 'motivation']),
    ('Arts',        ['art history', 'visual arts', 'music theory', 'film studies',
                     'photography -- art', 'architecture -- history']),
]

# Fiction genre signals (post-1923 mostly, but also checked)
FICTION_GENRE_SIGNALS = [
    ('Mystery',       ['detective and mystery stories', 'mystery fiction', 'detective fiction',
                       'crime fiction', 'thriller fiction', 'suspense fiction',
                       'mystery', 'detective', 'thriller', 'suspense', 'noir']),
    ('Modern Fiction',['science fiction', 'fantasy fiction', 'dystopian fiction', 'dystopia',
                       'speculative fiction', 'space opera', 'urban fantasy', 'high fantasy',
                       'comic science fiction', 'humorous science fiction',
                       'science fiction and fantasy', 'fantasy']),
]


def classify(subjects, year=None, author=''):
    """
    Classify a book into one of the 11 library categories.

    Strategy:
    1. Indian Literature: check author name
    2. Non-fiction signals: strong keyword match → nonfiction category
    3. Pre-1923: Default to Classic Literature (OL subject data is too noisy for old books)
    4. Post-1923: Check fiction genre signals, default to Fiction
    """
    text = ' | '.join(s.lower() for s in subjects)
    author_l = author.lower()

    # 1. Indian Literature by author
    if any(a in author_l for a in INDIAN_AUTHORS):
        return 'Indian Literature'
    if any(kw in text for kw in ['indian literature', 'bengali fiction', 'hindi fiction',
                                   'indian fiction', 'bengali literature']):
        return 'Indian Literature'

    # 2. Non-fiction signals (apply at any publication year)
    for category, signals in NONFICTION_SIGNALS:
        for sig in signals:
            # Use word boundary for single words, substring for phrases
            if ' ' in sig:
                if sig in text:
                    return category
            else:
                if re.search(r'\b' + re.escape(sig) + r'\b', text):
                    return category

    # 3. Pre-1923 → Classic Literature (subject tags are too inconsistent for old books)
    if year and year < 1923:
        return 'Classic Literature'

    # 4. Post-1923: check fiction genre signals
    for category, signals in FICTION_GENRE_SIGNALS:
        for sig in signals:
            if ' ' in sig:
                if sig in text:
                    return category
            else:
                if re.search(r'\b' + re.escape(sig) + r'\b', text):
                    return category

    # 5. Year-unknown but published before ~1950 and no genre signal → Classic Literature
    if year and year < 1950 and 'fiction' in text:
        return 'Classic Literature'

    return 'Fiction'


def fetch_ol(isbn):
    """Returns (subjects_list, first_publish_year) from Open Library."""
    url = (f'https://openlibrary.org/search.json?q=isbn:{isbn}'
           f'&fields=subject,first_publish_year,author_name&limit=1')
    req = urllib.request.Request(url, headers={'User-Agent': 'Librify/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        docs = data.get('docs', [])
        if not docs:
            return [], None, ''
        doc = docs[0]
        author = ', '.join(doc.get('author_name', []))
        return doc.get('subject', []), doc.get('first_publish_year'), author
    except Exception as e:
        print(f'  OL error: {e}')
        return [], None


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    cats = {row['name']: row['id']
            for row in conn.execute('SELECT id, name FROM categories')}
    print('Categories:', cats)

    books = conn.execute('SELECT id, isbn, title, author, category_id FROM books ORDER BY id').fetchall()
    print(f'\nClassifying {len(books)} books...\n')

    updated = 0
    unchanged = 0
    failed = 0

    for book in books:
        isbn = book['isbn'].replace('-', '').replace(' ', '')
        subjects, year, ol_author = fetch_ol(isbn)
        author = ol_author or book['author'] or ''

        if not subjects and not year:
            # Year-only fallback from book record itself
            print(f'  [{book["id"]}] {book["title"][:50]} — no OL data, skipping')
            failed += 1
            time.sleep(0.3)
            continue

        category = classify(subjects, year, author)
        cat_id = cats.get(category)
        if cat_id is None:
            print(f'  [{book["id"]}] {book["title"][:50]} — unknown category "{category}"')
            failed += 1
            time.sleep(0.3)
            continue

        old_cat_id = book['category_id']
        old_cat_name = next((k for k, v in cats.items() if v == old_cat_id), '?')

        if cat_id == old_cat_id:
            print(f'  [{book["id"]}] {book["title"][:45]} — {category} (unchanged)')
            unchanged += 1
        else:
            conn.execute('UPDATE books SET category_id = ? WHERE id = ?', (cat_id, book['id']))
            conn.commit()
            print(f'  [{book["id"]}] {book["title"][:45]}')
            print(f'       {old_cat_name} -> {category}  (subjects: {", ".join(subjects[:3])})')
            updated += 1

        time.sleep(0.4)   # be polite to Open Library

    print(f'\nDone. Updated: {updated}, Unchanged: {unchanged}, Failed/skipped: {failed}')


if __name__ == '__main__':
    main()
