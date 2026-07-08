"""Frozen Strands puzzles — perfect-tiling layouts (see scripts/build_strands.py).

DO NOT hand-edit paths: every board is a verified perfect tiling of the 6x5
grid (all 30 cells used once, 8-directional snakes that never cross, spanning
spangram). The runtime serves these directly and re-verifies on load.
"""

STRANDS_PUZZLES = [
    {
        "theme": 'Epic Heroes',
        "why": 'These heroes march through the Greek epics — none longer or more storied than the Odyssey.',
        "width": 6, "height": 5,
        "spangram": 'ODYSSEY',
        "grid": ['YSHEAJ', 'ESATSS', 'SANEEO', 'YESUAN', 'ODSIRP'],
        "entries": [
            {"word": 'ODYSSEY', "spangram": True, "cells": [(4,0), (4,1), (3,0), (2,0), (1,1), (1,0), (0,0)]},
            {"word": 'AENEAS', "spangram": False, "cells": [(2,1), (3,1), (2,2), (2,3), (1,2), (0,1)]},
            {"word": 'PARIS', "spangram": False, "cells": [(4,5), (3,4), (4,4), (4,3), (4,2)]},
            {"word": 'JASON', "spangram": False, "cells": [(0,5), (0,4), (1,5), (2,5), (3,5)]},
            {"word": 'THESEUS', "spangram": False, "cells": [(1,3), (0,2), (0,3), (1,4), (2,4), (3,3), (3,2)]},
        ],
    },
    {
        "theme": 'Gods of Olympus',
        "why": 'Mount Olympus is the cloud-wreathed home of these Olympian gods.',
        "width": 6, "height": 5,
        "spangram": 'OLYMPUS',
        "grid": ['SIMERA', 'OLARTS', 'OYMPES', 'PLSEUE', 'AOLMRH'],
        "entries": [
            {"word": 'OLYMPUS', "spangram": True, "cells": [(1,0), (1,1), (2,1), (2,2), (2,3), (3,4), (2,5)]},
            {"word": 'ARES', "spangram": False, "cells": [(1,2), (1,3), (2,4), (1,5)]},
            {"word": 'APOLLO', "spangram": False, "cells": [(4,0), (3,0), (2,0), (3,1), (4,2), (4,1)]},
            {"word": 'HERMES', "spangram": False, "cells": [(4,5), (3,5), (4,4), (4,3), (3,3), (3,2)]},
            {"word": 'ARTEMIS', "spangram": False, "cells": [(0,5), (0,4), (1,4), (0,3), (0,2), (0,1), (0,0)]},
        ],
    },
    {
        "theme": 'Famous Detectives',
        "why": 'Each is a celebrated fictional detective who cracks impossible cases.',
        "width": 6, "height": 5,
        "spangram": 'DETECTIVE',
        "grid": ['ETEDES', 'DAEDUR', 'PCOHPO', 'STILIM', 'EVMESN'],
        "entries": [
            {"word": 'DETECTIVE', "spangram": True, "cells": [(1,3), (0,2), (0,1), (1,2), (2,1), (3,1), (3,2), (4,1), (4,0)]},
            {"word": 'HOLMES', "spangram": False, "cells": [(2,3), (2,2), (3,3), (4,2), (4,3), (4,4)]},
            {"word": 'MORSE', "spangram": False, "cells": [(3,5), (2,5), (1,5), (0,5), (0,4)]},
            {"word": 'DUPIN', "spangram": False, "cells": [(0,3), (1,4), (2,4), (3,4), (4,5)]},
            {"word": 'SPADE', "spangram": False, "cells": [(3,0), (2,0), (1,1), (1,0), (0,0)]},
        ],
    },
    {
        "theme": "The Bard's Players",
        "why": 'Every one of these characters sprang from the pen of William Shakespeare.',
        "width": 6, "height": 5,
        "spangram": 'SHAKESPEARE',
        "grid": ['ETOCKE', 'IMRURA', 'LESHPE', 'UOASPL', 'JKERAE'],
        "entries": [
            {"word": 'SHAKESPEARE', "spangram": True, "cells": [(2,2), (2,3), (3,2), (4,1), (4,2), (3,3), (3,4), (2,5), (1,5), (1,4), (0,5)]},
            {"word": 'ROMEO', "spangram": False, "cells": [(1,2), (0,2), (1,1), (2,1), (3,1)]},
            {"word": 'JULIET', "spangram": False, "cells": [(4,0), (3,0), (2,0), (1,0), (0,0), (0,1)]},
            {"word": 'LEAR', "spangram": False, "cells": [(3,5), (4,5), (4,4), (4,3)]},
            {"word": 'PUCK', "spangram": False, "cells": [(2,4), (1,3), (0,3), (0,4)]},
        ],
    },
    {
        "theme": 'Fantasy Realms',
        "why": 'Each is an unforgettable realm dreamed up in fantasy literature.',
        "width": 6, "height": 5,
        "spangram": 'FANTASY',
        "grid": ['RAMELO', 'FOCNTY', 'AHAASI', 'ONTORH', 'RDRMES'],
        "entries": [
            {"word": 'FANTASY', "spangram": True, "cells": [(1,0), (2,0), (3,1), (3,2), (2,3), (2,4), (1,5)]},
            {"word": 'MORDOR', "spangram": False, "cells": [(4,3), (3,3), (4,2), (4,1), (3,0), (4,0)]},
            {"word": 'SHIRE', "spangram": False, "cells": [(4,5), (3,5), (2,5), (3,4), (4,4)]},
            {"word": 'ROHAN', "spangram": False, "cells": [(0,0), (1,1), (2,1), (2,2), (1,3)]},
            {"word": 'CAMELOT', "spangram": False, "cells": [(1,2), (0,1), (0,2), (0,3), (0,4), (0,5), (1,4)]},
        ],
    },
    {
        "theme": 'Book Genres',
        "why": 'Browse any library and you sort its books into categories exactly like these.',
        "width": 6, "height": 5,
        "spangram": 'CATEGORIES',
        "grid": ['SSYYRT', 'EIANAE', 'ROTFYO', 'GECRMP', 'TAETSY'],
        "entries": [
            {"word": 'CATEGORIES', "spangram": True, "cells": [(3,2), (4,1), (4,0), (3,1), (3,0), (2,1), (2,0), (1,1), (1,0), (0,0)]},
            {"word": 'MYSTERY', "spangram": False, "cells": [(3,4), (4,5), (4,4), (4,3), (4,2), (3,3), (2,4)]},
            {"word": 'FANTASY', "spangram": False, "cells": [(2,3), (1,4), (1,3), (2,2), (1,2), (0,1), (0,2)]},
            {"word": 'POETRY', "spangram": False, "cells": [(3,5), (2,5), (1,5), (0,5), (0,4), (0,3)]},
        ],
    },
    {
        "theme": "The Poet's Craft",
        "why": 'Sonnets, stanzas and the well-turned metaphor are the poet’s stock-in-trade.',
        "width": 6, "height": 5,
        "spangram": 'METAPHOR',
        "grid": ['ONASRH', 'HRZTHY', 'PAHYRM', 'ATMTEK', 'MEHAIU'],
        "entries": [
            {"word": 'METAPHOR', "spangram": True, "cells": [(4,0), (4,1), (3,1), (3,0), (2,0), (1,0), (0,0), (1,1)]},
            {"word": 'STANZA', "spangram": False, "cells": [(0,3), (1,3), (0,2), (0,1), (1,2), (2,1)]},
            {"word": 'RHYME', "spangram": False, "cells": [(0,4), (0,5), (1,5), (2,5), (3,4)]},
            {"word": 'HAIKU', "spangram": False, "cells": [(4,2), (4,3), (4,4), (3,5), (4,5)]},
            {"word": 'RHYTHM', "spangram": False, "cells": [(2,4), (1,4), (2,3), (3,3), (2,2), (3,2)]},
        ],
    },
    {
        "theme": 'In the Library',
        "why": 'The librarian keeps the shelves, the catalogue and the quiet reading in order.',
        "width": 6, "height": 5,
        "spangram": 'LIBRARIAN',
        "grid": ['GICLBR', 'NNFTIA', 'LIOIRI', 'EDTACA', 'NALOGN'],
        "entries": [
            {"word": 'LIBRARIAN', "spangram": True, "cells": [(0,3), (1,4), (0,4), (0,5), (1,5), (2,4), (2,5), (3,5), (4,5)]},
            {"word": 'CATALOG', "spangram": False, "cells": [(3,4), (3,3), (3,2), (4,1), (4,2), (4,3), (4,4)]},
            {"word": 'FICTION', "spangram": False, "cells": [(1,2), (0,1), (0,2), (1,3), (2,3), (2,2), (1,1)]},
            {"word": 'LENDING', "spangram": False, "cells": [(2,0), (3,0), (4,0), (3,1), (2,1), (1,0), (0,0)]},
        ],
    },
]
