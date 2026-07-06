"""
Wordplay — member-side daily mini-games. Fully offline & deterministic.

Two games. The puzzle is a pure function of the date, so every member gets the
same board each day (fair leaderboard) and it changes automatically at midnight:

  • Odd One Out — Kahoot-style literary trivia. 5 questions across classic and
                  modern literature, authors, characters, plots, genres, quotes,
                  mythology, fantasy, sci-fi, children's, mystery and world
                  literature. Four options, 7 seconds each; faster + harder =
                  more points. Every answer teaches something to nudge reading.
  • Strands     — themed word-hunt (NYT-Strands style), built from the library's
                  own catalogue. A grid hides several theme words on snaking
                  paths; trace them by tapping adjacent letters.

Coins: finishing a game awards 1 coin, once per game per day (enforced by the
game_plays UNIQUE constraint). Coins buy fee-waiver vouchers. Scores feed a
weekly leaderboard that resets every Monday.
"""
import hashlib
import random
from collections import defaultdict
from datetime import date, timedelta

from app.database import get_db

# ── Economy ──────────────────────────────────────────────────────────────
COIN_PER_GAME = 1
ROUND_SECONDS = 7
ODDBOOK_ROUNDS = 5

VOUCHER_TIERS = {
    'Bronze': {'coins': 850,  'credit': 10.0},
    'Silver': {'coins': 2000, 'credit': 25.0},
    'Gold':   {'coins': 5000, 'credit': 50.0},
}


# ── Deterministic seeding ────────────────────────────────────────────────

def _rng(date_str, salt):
    """A per-day, per-game random stream — same date ⇒ same puzzle."""
    h = hashlib.sha256(f'{date_str}:{salt}'.encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def _today():
    return date.today().isoformat()


def _week_start(d=None):
    """Monday of the given date's ISO week (leaderboard reset boundary)."""
    d = d or date.today()
    return (d - timedelta(days=d.weekday())).isoformat()


# ══════════════════════════════════════════════════════════════════════════
# GAME 1 — Odd One Out (literary trivia)
# ══════════════════════════════════════════════════════════════════════════
#
# A curated, offline bank of literary questions. Each entry:
#   d = difficulty ('easy' | 'medium' | 'hard')
#   t = topic label shown above the question
#   q = the question
#   a = the correct answer (kept first here; options are shuffled per-day)
#   x = three plausible distractors
#   e = a one-line explanation shown after answering — the teaching moment that
#       nudges the member toward a book they might read next.
#
# Facts are deliberately interesting-but-fair (never trick questions). Keep this
# bank growing; the daily picker just needs ≥2 easy, ≥2 medium and ≥1 hard.

_TRIVIA = [
    # ── Easy ──────────────────────────────────────────────────────────────
    {'d': 'easy', 't': 'Classic literature', 'q': 'Who wrote Pride and Prejudice?',
     'a': 'Jane Austen', 'x': ['Charlotte Brontë', 'George Eliot', 'Emily Dickinson'],
     'e': 'Jane Austen published Pride and Prejudice in 1813 — the sparkling romance of Elizabeth Bennet and Mr Darcy, still one of the best-loved novels in English.'},
    {'d': 'easy', 't': 'Playwrights', 'q': 'Who wrote the play Romeo and Juliet?',
     'a': 'William Shakespeare', 'x': ['Christopher Marlowe', 'Ben Jonson', 'Geoffrey Chaucer'],
     'e': 'Shakespeare wrote Romeo and Juliet around 1595 — the tale of the "star-cross’d lovers" that still defines tragic romance.'},
    {'d': 'easy', 't': "Children's books", 'q': "In the Harry Potter series, what is the name of Harry's pet owl?",
     'a': 'Hedwig', 'x': ['Errol', 'Hermes', 'Crookshanks'],
     'e': "Hedwig is Harry's snowy owl and loyal companion. (Crookshanks is Hermione's cat, and Errol is the Weasleys' owl.)"},
    {'d': 'easy', 't': 'Fantasy', 'q': 'In The Chronicles of Narnia, what kind of animal is Aslan?',
     'a': 'A lion', 'x': ['A tiger', 'A bear', 'A wolf'],
     'e': 'Aslan the great lion is the heart of C.S. Lewis’s Narnia — start with The Lion, the Witch and the Wardrobe.'},
    {'d': 'easy', 't': 'Authors', 'q': 'Who wrote The Adventures of Tom Sawyer?',
     'a': 'Mark Twain', 'x': ['Jack London', 'Nathaniel Hawthorne', 'Herman Melville'],
     'e': 'Mark Twain (Samuel Clemens) drew on his Mississippi boyhood for Tom Sawyer (1876) and its sequel, Huckleberry Finn.'},
    {'d': 'easy', 't': 'Famous characters', 'q': "What is the first name of Sherlock Holmes's companion, Dr Watson?",
     'a': 'John', 'x': ['James', 'Henry', 'Edward'],
     'e': 'Dr John H. Watson narrates most of Arthur Conan Doyle’s Sherlock Holmes stories — begin with A Study in Scarlet.'},
    {'d': 'easy', 't': 'Classic literature', 'q': 'Who wrote Oliver Twist and Great Expectations?',
     'a': 'Charles Dickens', 'x': ['Thomas Hardy', 'H.G. Wells', 'Rudyard Kipling'],
     'e': 'Charles Dickens gave us Oliver, Pip, Scrooge and a whole world of Victorian London across novels first sold in monthly instalments.'},
    {'d': 'easy', 't': 'Mythology', 'q': 'In Greek mythology, who is the king of the gods?',
     'a': 'Zeus', 'x': ['Poseidon', 'Hades', 'Apollo'],
     'e': 'Zeus rules Olympus with his thunderbolt. For a lively way in, try Stephen Fry’s Mythos or Rick Riordan’s Percy Jackson.'},
    {'d': 'easy', 't': 'Fantasy', 'q': 'Which J.R.R. Tolkien novel introduces the hobbit Bilbo Baggins?',
     'a': 'The Hobbit', 'x': ['The Silmarillion', 'The Two Towers', 'The Return of the King'],
     'e': 'The Hobbit (1937) sends Bilbo on an unexpected journey — the gateway to Tolkien’s Middle-earth and The Lord of the Rings.'},
    {'d': 'easy', 't': "Children's books", 'q': 'Who wrote Charlie and the Chocolate Factory?',
     'a': 'Roald Dahl', 'x': ['Dr. Seuss', 'C.S. Lewis', 'E.B. White'],
     'e': 'Roald Dahl’s golden-ticket classic (1964) sits beside Matilda and The BFG in his mischievous, much-loved shelf.'},
    {'d': 'easy', 't': 'Quotes', 'q': '"To be, or not to be" is the opening of a famous speech in which play?',
     'a': 'Hamlet', 'x': ['Macbeth', 'Othello', 'King Lear'],
     'e': 'Hamlet’s soliloquy weighs life against death — arguably the most quoted lines in all of Shakespeare.'},
    {'d': 'easy', 't': 'Modern novels', 'q': 'Who wrote the Percy Jackson and the Olympians series?',
     'a': 'Rick Riordan', 'x': ['Suzanne Collins', 'Stephenie Meyer', 'J.K. Rowling'],
     'e': 'Rick Riordan reimagines Greek myth for modern readers, starting with The Lightning Thief.'},
    {'d': 'easy', 't': 'Famous characters', 'q': "What kind of creature is the title character of Bram Stoker's Dracula?",
     'a': 'A vampire', 'x': ['A werewolf', 'A ghost', 'A zombie'],
     'e': 'Count Dracula (1897) is the vampire who shaped every one that followed — the original gothic horror novel.'},
    {'d': 'easy', 't': 'Classic literature', 'q': 'Who wrote Little Women?',
     'a': 'Louisa May Alcott', 'x': ['L.M. Montgomery', 'Frances Hodgson Burnett', 'Jane Austen'],
     'e': 'Louisa May Alcott followed the March sisters — Jo, Meg, Beth and Amy — in Little Women (1868), still endlessly re-read and re-filmed.'},
    {'d': 'easy', 't': "Children's books", 'q': 'In The Jungle Book, what kind of animal is Baloo?',
     'a': 'A bear', 'x': ['A panther', 'A tiger', 'A wolf'],
     'e': 'Baloo the bear teaches Mowgli the law of the jungle in Rudyard Kipling’s 1894 story collection.'},
    {'d': 'easy', 't': 'Odd one out', 'q': 'Which of these did William Shakespeare NOT write?',
     'a': 'Pride and Prejudice', 'x': ['Macbeth', 'Hamlet', 'Othello'],
     'e': 'Pride and Prejudice is Jane Austen’s — the other three are Shakespeare tragedies.'},

    # ── Medium ────────────────────────────────────────────────────────────
    {'d': 'medium', 't': 'World literature', 'q': 'Who wrote One Hundred Years of Solitude?',
     'a': 'Gabriel García Márquez', 'x': ['Jorge Luis Borges', 'Isabel Allende', 'Pablo Neruda'],
     'e': 'García Márquez’s 1967 saga of the Buendía family is the landmark of magical realism — a dazzling place to meet Latin American fiction.'},
    {'d': 'medium', 't': 'Quotes', 'q': '"Call me Ishmael" is the opening line of which novel?',
     'a': 'Moby-Dick', 'x': ['The Old Man and the Sea', 'Treasure Island', 'Robinson Crusoe'],
     'e': 'Herman Melville’s Moby-Dick (1851) opens with those three words and sails into obsession, the sea, and the white whale.'},
    {'d': 'medium', 't': 'Russian literature', 'q': 'Who wrote Crime and Punishment?',
     'a': 'Fyodor Dostoevsky', 'x': ['Leo Tolstoy', 'Anton Chekhov', 'Ivan Turgenev'],
     'e': 'Dostoevsky’s 1866 novel follows Raskolnikov through guilt and redemption — a gripping doorway into Russian literature.'},
    {'d': 'medium', 't': 'Science fiction', 'q': "In George Orwell's 1984, what is the name of the Party's all-seeing leader?",
     'a': 'Big Brother', 'x': ['O’Brien', 'Emmanuel Goldstein', 'The Controller'],
     'e': '"Big Brother is watching you." Orwell’s 1949 dystopia gave us doublethink, thoughtcrime and a vocabulary we still use.'},
    {'d': 'medium', 't': 'Modern novels', 'q': 'Which dystopian series is set in the nation of Panem, with its Capitol and Districts?',
     'a': 'The Hunger Games', 'x': ['Divergent', 'The Maze Runner', 'Uglies'],
     'e': 'Suzanne Collins’s The Hunger Games follows Katniss Everdeen in a fight for survival — and a spark of rebellion.'},
    {'d': 'medium', 't': 'Classic literature', 'q': 'Who wrote The Great Gatsby?',
     'a': 'F. Scott Fitzgerald', 'x': ['Ernest Hemingway', 'John Steinbeck', 'William Faulkner'],
     'e': 'Fitzgerald’s 1925 portrait of Jazz-Age longing and Jay Gatsby’s green light is a short, shimmering American classic.'},
    {'d': 'medium', 't': 'Mystery', 'q': 'Which author created the Belgian detective Hercule Poirot?',
     'a': 'Agatha Christie', 'x': ['Dorothy L. Sayers', 'Arthur Conan Doyle', 'Raymond Chandler'],
     'e': 'Agatha Christie — the best-selling novelist of all time — introduced Poirot and his "little grey cells" in The Mysterious Affair at Styles.'},
    {'d': 'medium', 't': 'World literature', 'q': 'Who wrote Things Fall Apart, a cornerstone of modern African literature?',
     'a': 'Chinua Achebe', 'x': ['Wole Soyinka', 'Ngũgĩ wa Thiong’o', 'Ben Okri'],
     'e': 'Chinua Achebe’s 1958 novel tells of Okonkwo and the arrival of colonialism in Igbo Nigeria — one of the most widely read African novels.'},
    {'d': 'medium', 't': 'Mythology', 'q': "In Norse mythology, what is the name of Thor's hammer?",
     'a': 'Mjölnir', 'x': ['Gungnir', 'Gram', 'Skofnung'],
     'e': 'Mjölnir always returns to Thor’s hand. (Gungnir is Odin’s spear.) Explore it in the Prose Edda or Neil Gaiman’s Norse Mythology.'},
    {'d': 'medium', 't': 'Quotes', 'q': '"It was the best of times, it was the worst of times" opens which novel?',
     'a': 'A Tale of Two Cities', 'x': ['Great Expectations', 'Bleak House', 'Hard Times'],
     'e': 'Dickens set A Tale of Two Cities (1859) in London and Paris during the French Revolution — one of the best-selling novels ever written.'},
    {'d': 'medium', 't': 'Fantasy', 'q': 'Who wrote the epic fantasy series A Song of Ice and Fire?',
     'a': 'George R.R. Martin', 'x': ['Robert Jordan', 'Brandon Sanderson', 'Terry Pratchett'],
     'e': 'George R.R. Martin’s series (beginning with A Game of Thrones) trades tidy heroes for tangled politics and grey morality.'},
    {'d': 'medium', 't': 'Famous characters', 'q': 'Which novel is narrated by a young girl named Scout Finch?',
     'a': 'To Kill a Mockingbird', 'x': ['The Help', 'Of Mice and Men', 'The Color Purple'],
     'e': 'Harper Lee’s To Kill a Mockingbird (1960) sees justice and prejudice in 1930s Alabama through Scout’s eyes.'},
    {'d': 'medium', 't': 'World literature', 'q': 'Who wrote Don Quixote, often called the first modern novel?',
     'a': 'Miguel de Cervantes', 'x': ['Lope de Vega', 'Dante Alighieri', 'Victor Hugo'],
     'e': 'Cervantes’s tale of the deluded knight and his squire Sancho Panza (1605) practically invented the novel as we know it.'},
    {'d': 'medium', 't': 'Science fiction', 'q': 'Who wrote the Foundation series of science-fiction novels?',
     'a': 'Isaac Asimov', 'x': ['Arthur C. Clarke', 'Ray Bradbury', 'Philip K. Dick'],
     'e': 'Asimov’s Foundation imagines "psychohistory" predicting the fall of a galactic empire — a pillar of classic sci-fi.'},
    {'d': 'medium', 't': 'Odd one out', 'q': 'Which of these novels is NOT by Jane Austen?',
     'a': 'Jane Eyre', 'x': ['Emma', 'Persuasion', 'Sense and Sensibility'],
     'e': 'Jane Eyre is Charlotte Brontë’s — the others are all Austen. An easy pair to mix up, but very different books.'},
    {'d': 'medium', 't': 'Literary genres', 'q': "Ursula K. Le Guin's A Wizard of Earthsea belongs to which genre?",
     'a': 'Fantasy', 'x': ['Mystery', 'Historical fiction', 'Romance'],
     'e': 'Le Guin’s Earthsea is a landmark of fantasy — a young mage, a school of wizardry, and a shadow he must name.'},

    # ── Hard ──────────────────────────────────────────────────────────────
    {'d': 'hard', 't': 'Russian literature', 'q': 'Which novel opens, "Happy families are all alike; every unhappy family is unhappy in its own way"?',
     'a': 'Anna Karenina', 'x': ['War and Peace', 'Madame Bovary', 'Middlemarch'],
     'e': 'Leo Tolstoy opens Anna Karenina (1878) with that famous line before charting love, society and tragedy in imperial Russia.'},
    {'d': 'hard', 't': 'World literature', 'q': 'Which Gabriel García Márquez novel follows the lifelong love of Florentino Ariza?',
     'a': 'Love in the Time of Cholera', 'x': ['One Hundred Years of Solitude', 'Chronicle of a Death Foretold', 'The Autumn of the Patriarch'],
     'e': 'Love in the Time of Cholera (1985) waits over fifty years for love to be requited — patient, lush and unforgettable.'},
    {'d': 'hard', 't': 'Modernism', 'q': 'Who wrote the modernist novel To the Lighthouse?',
     'a': 'Virginia Woolf', 'x': ['Katherine Mansfield', 'E.M. Forster', 'Edith Wharton'],
     'e': 'Virginia Woolf’s 1927 novel flows through its characters’ inner lives — a beautiful introduction to stream-of-consciousness writing.'},
    {'d': 'hard', 't': 'Mythology', 'q': "In Dante's Divine Comedy, who guides Dante through Hell?",
     'a': 'Virgil', 'x': ['Beatrice', 'Homer', 'Aristotle'],
     'e': 'The Roman poet Virgil leads Dante through the Inferno; Beatrice takes over for Paradise. A grand tour of the medieval imagination.'},
    {'d': 'hard', 't': 'World literature', 'q': 'Who wrote Beloved, winner of the 1988 Pulitzer Prize for Fiction?',
     'a': 'Toni Morrison', 'x': ['Alice Walker', 'Maya Angelou', 'Zora Neale Hurston'],
     'e': 'Toni Morrison, later a Nobel laureate, wrote Beloved (1987) about slavery’s haunting aftermath — searing and essential.'},
    {'d': 'hard', 't': 'Classic literature', 'q': 'Who wrote the 1952 novel Invisible Man, about a nameless Black narrator?',
     'a': 'Ralph Ellison', 'x': ['James Baldwin', 'Richard Wright', 'Langston Hughes'],
     'e': 'Ralph Ellison’s Invisible Man won the National Book Award and remains a landmark of American literature. (Not to be confused with H.G. Wells’s sci-fi tale.)'},
    {'d': 'hard', 't': 'World literature', 'q': 'Who wrote Midnight’s Children, which won the Booker Prize in 1981?',
     'a': 'Salman Rushdie', 'x': ['V.S. Naipaul', 'R.K. Narayan', 'Arundhati Roy'],
     'e': 'Salman Rushdie ties his hero’s life to India’s independence in Midnight’s Children — later voted the "Booker of Bookers".'},
    {'d': 'hard', 't': 'Mythology', 'q': 'In Greek legend, whose face is said to have "launched a thousand ships"?',
     'a': 'Helen of Troy', 'x': ['Cassandra', 'Penelope', 'Aphrodite'],
     'e': 'Helen’s abduction sparks the Trojan War in Homer’s Iliad — the line itself comes from Marlowe’s play Doctor Faustus.'},
    {'d': 'hard', 't': 'Science fiction', 'q': 'Who wrote Do Androids Dream of Electric Sheep?, the basis for Blade Runner?',
     'a': 'Philip K. Dick', 'x': ['William Gibson', 'Robert Heinlein', 'Arthur C. Clarke'],
     'e': 'Philip K. Dick’s 1968 novel asks what makes us human — the seed of the film Blade Runner and a modern sci-fi touchstone.'},
    {'d': 'hard', 't': 'Mystery', 'q': 'Who wrote The Name of the Rose, a murder mystery set in a medieval monastery?',
     'a': 'Umberto Eco', 'x': ['Italo Calvino', 'Primo Levi', 'Arturo Pérez-Reverte'],
     'e': 'Umberto Eco’s 1980 debut blends a Sherlock-style investigation with medieval philosophy — clever, atmospheric and hugely popular.'},
    {'d': 'hard', 't': 'Classic literature', 'q': 'Who wrote The Brothers Karamazov, his final novel?',
     'a': 'Fyodor Dostoevsky', 'x': ['Nikolai Gogol', 'Boris Pasternak', 'Mikhail Bulgakov'],
     'e': 'Dostoevsky’s 1880 masterpiece pits faith against doubt through three very different brothers — the summit of his work.'},
    {'d': 'hard', 't': 'Poetry & epics', 'q': 'Which ancient Greek epic recounts the ten-year voyage home of Odysseus?',
     'a': 'The Odyssey', 'x': ['The Iliad', 'The Aeneid', 'The Metamorphoses'],
     'e': 'Homer’s Odyssey follows Odysseus past the Cyclops, Sirens and Circe — the original adventure story. Emily Wilson’s translation is a great start.'},
]

# Difficulty pattern for the 5-question game: Easy, Medium, Easy, Hard, Medium.
_DIFFICULTY_PATTERN = ['easy', 'medium', 'easy', 'hard', 'medium']

# Points per correct answer: (base, max speed bonus). Harder questions and
# quicker answers score more. Both the client (live score) and this server
# (authoritative score) use the identical formula so they always agree.
_POINTS = {'easy': (100, 100), 'medium': (150, 150), 'hard': (200, 200)}


def generate_oddbook(date_str):
    """Pick the day's 5 trivia questions deterministically.

    Follows _DIFFICULTY_PATTERN (Easy/Medium/Easy/Hard/Medium), never repeats a
    question within a game, and shuffles each question's four options — all from
    a date-seeded RNG so every member sees the same board on a given day. The
    correct index + explanation are included so the client can show instant
    feedback; the score is still recomputed server-side on submit.
    """
    rng = _rng(date_str, 'oddbook')

    by_diff = defaultdict(list)
    for item in _TRIVIA:
        by_diff[item['d']].append(item)

    # Draw enough distinct questions of each difficulty up front, then lay them
    # out in the pattern order.
    picks = {}
    for diff in set(_DIFFICULTY_PATTERN):
        need = _DIFFICULTY_PATTERN.count(diff)
        pool = list(by_diff.get(diff, []))
        rng.shuffle(pool)
        if len(pool) < need:                      # tiny-bank safety net
            pool = (pool * ((need // max(1, len(pool))) + 1))[:need] if pool else []
        picks[diff] = pool[:need]

    cursor = defaultdict(int)
    rounds = []
    for diff in _DIFFICULTY_PATTERN:
        item = picks[diff][cursor[diff]]
        cursor[diff] += 1
        options = [item['a']] + list(item['x'])
        rng.shuffle(options)
        rounds.append({
            'question': item['q'],
            'topic': item['t'],
            'difficulty': diff,
            'options': options,
            'answer': options.index(item['a']),   # index of the correct option
            'correct': item['a'],
            'explanation': item['e'],
        })
    return rounds


def score_oddbook(date_str, answers):
    """Authoritatively score a submitted Odd One Out play.

    answers: [{round, choice, ms}] — choice is the selected option index (or
    null / -1 when the 7s ran out), ms is the time taken. Correct answers earn a
    difficulty base plus a linear speed bonus over the round window. Also returns
    the correct-answer count and best streak for the end screen.
    """
    puzzle = generate_oddbook(date_str)
    total = 0
    correct_count = 0
    streak = 0
    best_streak = 0
    details = []
    for i, rnd in enumerate(puzzle):
        given = next((a for a in answers if a.get('round') == i), None)
        choice = given.get('choice') if given else None
        correct = choice is not None and choice == rnd['answer']
        pts = 0
        if correct:
            base, speed_max = _POINTS[rnd['difficulty']]
            ms = given.get('ms') or ROUND_SECONDS * 1000
            remaining = max(0, ROUND_SECONDS * 1000 - ms)
            pts = base + round(speed_max * remaining / (ROUND_SECONDS * 1000))
            correct_count += 1
            streak += 1
            best_streak = max(best_streak, streak)
        else:
            streak = 0
        total += pts
        details.append({
            'round': i, 'correct': correct, 'answer': rnd['answer'],
            'correct_text': rnd['correct'], 'points': pts,
        })
    summary = {'rounds': details, 'correct': correct_count,
               'wrong': len(puzzle) - correct_count, 'best_streak': best_streak,
               'total': len(puzzle)}
    return total, summary


# Strands now lives in app/services/strands_service.py — a full NYT-style word
# hunt with a spangram, its own stats, streaks and leaderboards. It still uses
# the shared economy below (record_play → daily coin + weekly points).


# ══════════════════════════════════════════════════════════════════════════
# Plays, coins, vouchers, leaderboard (shared by all games)
# ══════════════════════════════════════════════════════════════════════════

def has_played(member_id, game, date_str=None):
    db = get_db()
    row = db.execute(
        'SELECT score FROM game_plays WHERE member_id=? AND game=? AND play_date=?',
        (member_id, game, date_str or _today())
    ).fetchone()
    return row['score'] if row else None


def record_play(member_id, game, score):
    """Store the day's play and award the daily coin. Returns a result dict.
    Idempotent per day — a second attempt is rejected (already played)."""
    db = get_db()
    date_str = _today()
    if has_played(member_id, game, date_str) is not None:
        return {'already_played': True, 'score': has_played(member_id, game, date_str),
                'coin_awarded': 0, 'balance': coin_balance(member_id)}
    db.execute(
        'INSERT INTO game_plays (member_id, game, play_date, score) VALUES (?,?,?,?)',
        (member_id, game, date_str, score)
    )
    db.execute(
        'INSERT INTO game_coins (member_id, delta, reason) VALUES (?,?,?)',
        (member_id, COIN_PER_GAME, f'{game} daily play')
    )
    db.commit()
    return {'already_played': False, 'score': score, 'coin_awarded': COIN_PER_GAME,
            'balance': coin_balance(member_id)}


def coin_balance(member_id):
    db = get_db()
    row = db.execute('SELECT COALESCE(SUM(delta),0) AS bal FROM game_coins WHERE member_id=?',
                     (member_id,)).fetchone()
    return row['bal']


def redeem_voucher(member_id, tier):
    """Spend coins on a fee-waiver voucher. The voucher's rupee value lands in
    the member's waiver wallet and is immediately applied to any standing unpaid
    fines (coupon-at-checkout style). Raises ValueError on bad tier or
    insufficient balance."""
    from app.services import fine_credit_service
    tier = (tier or '').capitalize()
    if tier not in VOUCHER_TIERS:
        raise ValueError('Unknown voucher tier')
    cost = VOUCHER_TIERS[tier]['coins']
    credit = VOUCHER_TIERS[tier]['credit']
    balance = coin_balance(member_id)
    if balance < cost:
        raise ValueError(f'Not enough coins — need {cost}, you have {balance}')
    db = get_db()
    db.execute('INSERT INTO game_coins (member_id, delta, reason) VALUES (?,?,?)',
               (member_id, -cost, f'{tier} voucher'))
    db.execute('''INSERT INTO game_vouchers (member_id, tier, coins_spent, fine_credit, credit_remaining)
                  VALUES (?,?,?,?,?)''', (member_id, tier, cost, credit, credit))
    db.commit()
    # Bank it, then spend it on anything currently owed.
    applied = fine_credit_service.apply_member_credit(member_id)
    return {
        'tier': tier,
        'fine_credit': credit,
        'balance': coin_balance(member_id),
        'applied_to_fines': applied['applied'],
        'wallet_balance': applied['wallet_balance'],
        'outstanding': applied['outstanding'],
    }


def my_vouchers(member_id):
    db = get_db()
    rows = db.execute('''SELECT tier, coins_spent, fine_credit, credit_remaining, status, created_at
                         FROM game_vouchers WHERE member_id=? ORDER BY created_at DESC''',
                      (member_id,)).fetchall()
    return [dict(r) for r in rows]


def weekly_leaderboard(limit=20, member_id=None):
    """Top members by total score this ISO week (Monday reset). Also returns the
    requesting member's own rank even if they're outside the top `limit`."""
    db = get_db()
    week = _week_start()
    rows = db.execute('''
        SELECT gp.member_id,
               m.first_name || ' ' || m.last_name AS name,
               m.avatar_url,
               SUM(gp.score) AS points,
               COUNT(*) AS games
        FROM game_plays gp
        JOIN members m ON m.id = gp.member_id
        WHERE gp.play_date >= ?
        GROUP BY gp.member_id
        ORDER BY points DESC, games DESC
    ''', (week,)).fetchall()

    board = [{'rank': i + 1, 'member_id': r['member_id'], 'name': r['name'],
              'avatar_url': r['avatar_url'], 'points': r['points'], 'games': r['games']}
             for i, r in enumerate(rows)]

    me = next((row for row in board if row['member_id'] == member_id), None) if member_id else None
    return {'week_start': week, 'top': board[:limit], 'me': me}


def summary(member_id):
    """Everything the Wordplay home needs in one call."""
    from app.services import fine_credit_service
    return {
        'balance': coin_balance(member_id),
        'played_today': {
            'oddbook': has_played(member_id, 'oddbook') is not None,
            'strands': has_played(member_id, 'strands') is not None,
        },
        'tiers': VOUCHER_TIERS,
        'vouchers': my_vouchers(member_id),
        'wallet_balance': fine_credit_service.wallet_balance(member_id),
        'outstanding_fines': fine_credit_service.outstanding_total(member_id),
        'total_saved': fine_credit_service.total_saved(member_id),
        'waiver_history': fine_credit_service.waiver_history(member_id),
    }
