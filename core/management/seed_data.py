"""Seed data for the seed_dev command — constants only, no logic."""

SEED = 42
STUDENT_PASSWORD = "student123"

STUDENTS = [
    ("aakash", "Aakash", "Shrestha"),
    ("anisha", "Anisha", "Karki"),
    ("bikash", "Bikash", "Tamang"),
    ("deepika", "Deepika", "Adhikari"),
    ("hari", "Hari", "Paudel"),
    ("kabita", "Kabita", "Gurung"),
    ("manish", "Manish", "Bhattarai"),
    ("nirmala", "Nirmala", "Rai"),
    ("prabin", "Prabin", "Magar"),
    ("sabina", "Sabina", "Thapa"),
    ("sagar", "Sagar", "KC"),
    ("sunita", "Sunita", "Dahal"),
    ("sushant", "Sushant", "Pandey"),
    ("tara", "Tara", "Lama"),
    ("ujjwal", "Ujjwal", "Basnet"),
    ("yojana", "Yojana", "Maharjan"),
    ("roshan", "Roshan", "Shah"),
]

SUBJECTS = [
    # (code, name, program codes, is_core)
    ("EM101", "Engineering Mathematics I", ["CIVIL", "COMP", "MECH", "EEE"], True),
    ("EP101", "Engineering Physics", ["CIVIL", "COMP", "MECH"], True),
    ("CS201", "Computer Programming", ["COMP", "BSE"], True),
    ("CS202", "Data Structures and Algorithms", ["COMP", "BSE"], True),
    ("EE201", "Digital Logic", ["COMP", "EEE", "ECE"], True),
    ("ME201", "Engineering Mechanics", ["MECH", "CIVIL"], True),
    ("CE201", "Structural Analysis", ["CIVIL"], True),
    ("CS301", "Database Management Systems", ["COMP", "BSE"], False),
]

# Marks weightage per subject code — mirrors a plausible syllabus split.
SUBJECT_WEIGHTS = {
    "EM101": 8,
    "EP101": 6,
    "CS201": 6,
    "CS202": 10,
    "EE201": 6,
    "ME201": 8,
    "CE201": 10,
    "CS301": 6,
}

# Chapter weightage cycles by position — realistic non-uniform marks.
CHAPTER_WEIGHTS = [4, 8, 6, 10]

CHAPTERS = {
    "EM101": [
        "Limits and Continuity",
        "Differentiation",
        "Integration",
        "Differential Equations",
    ],
    "EP101": [
        "Simple Harmonic Motion",
        "Wave Optics",
        "Electrostatics",
        "Electromagnetism",
    ],
    "CS201": [
        "Control Flow and Functions",
        "Pointers and Memory",
        "File Handling",
        "OOP Basics",
    ],
    "CS202": [
        "Arrays and Strings",
        "Linked Lists",
        "Trees and Graphs",
        "Sorting Algorithms",
    ],
    "EE201": [
        "Logic Gates",
        "Boolean Algebra",
        "Combinational Circuits",
        "Sequential Circuits",
    ],
    "ME201": ["Statics of Particles", "Rigid Body Equilibrium", "Friction", "Dynamics"],
    "CE201": [
        "Influence Lines",
        "Deflection of Beams",
        "Indeterminate Structures",
        "Truss Analysis",
    ],
    "CS301": ["Relational Model", "SQL Queries", "Normalization", "Transactions"],
}

TOPICS = {
    "Limits and Continuity": [
        "Epsilon-Delta Definition",
        "L'Hôpital's Rule",
        "Continuity Tests",
    ],
    "Differentiation": ["Chain Rule", "Implicit Differentiation", "Maxima and Minima"],
    "Integration": [
        "Substitution Method",
        "Integration by Parts",
        "Definite Integrals",
    ],
    "Differential Equations": [
        "First Order ODEs",
        "Separable Equations",
        "Linear ODEs",
    ],
    "Arrays and Strings": [
        "Two Pointer Technique",
        "Sliding Window",
        "String Matching",
    ],
    "Linked Lists": ["Traversal", "Reversal", "Cycle Detection"],
    "Trees and Graphs": ["BFS and DFS", "Binary Search Trees", "Shortest Path"],
    "Sorting Algorithms": ["Merge Sort", "Quick Sort", "Heap Sort"],
    "Logic Gates": [
        "Universal Gates",
        "Gate-Level Minimization",
        "Half and Full Adders",
    ],
    "Boolean Algebra": ["De Morgan's Laws", "Karnaugh Maps", "SOP and POS Forms"],
}

QUESTION_BANK = [
    # (topic, question text, [correct, wrong, wrong, wrong], difficulty, explanation)
    (
        "Epsilon-Delta Definition",
        "What does lim(x→a) f(x) = L mean in the epsilon-delta sense?",
        [
            "For every ε>0 there exists δ>0 such that |x−a|<δ implies |f(x)−L|<ε",
            "For every δ>0 there exists ε>0 such that |f(x)−L|<ε implies |x−a|<δ",
            "f(x) equals L for all x near a",
            "f(x) is continuous at every point",
        ],
        "medium",
        "Outputs can be made arbitrarily close to L by picking δ in terms of ε.",
    ),
    (
        "Epsilon-Delta Definition",
        "What is a valid first step when proving a limit via epsilon-delta?",
        [
            "Work backwards from |f(x)−L|<ε to find a bound on |x−a|",
            "Assume δ = ε and substitute",
            "Differentiate f(x)",
            "Set x equal to a",
        ],
        "easy",
        "Scratch work starts from the target inequality to find δ from ε.",
    ),
    (
        "L'Hôpital's Rule",
        "L'Hôpital's rule applies directly to which indeterminate forms?",
        [
            "0/0 and ∞/∞",
            "0×∞ and ∞−∞",
            "1^∞ and 0^0",
            "All of the above without manipulation",
        ],
        "medium",
        "Only 0/0 and ∞/∞ qualify directly; others need algebraic manipulation first.",
    ),
    (
        "Chain Rule",
        "What is the derivative of sin(3x²)?",
        ["6x·cos(3x²)", "cos(3x²)", "3x·cos(3x²)", "6x·cos(6x)"],
        "easy",
        "Chain rule: outer derivative cos(3x²) times inner derivative 6x.",
    ),
    (
        "Chain Rule",
        "If y = ln(u) and u = x² + 1, what is dy/dx?",
        ["2x / (x² + 1)", "1 / (x² + 1)", "2x·ln(x² + 1)", "ln(2x)"],
        "easy",
        "dy/dx = (1/u)·du/dx = 2x/(x²+1).",
    ),
    (
        "Integration by Parts",
        "∫ x·eˣ dx equals:",
        ["eˣ(x − 1) + C", "x·eˣ + C", "eˣ(x + 1) + C", "x²eˣ / 2 + C"],
        "medium",
        "With u=x, dv=eˣdx: ∫xeˣdx = xeˣ − ∫eˣdx = eˣ(x−1) + C.",
    ),
    (
        "Definite Integrals",
        "What is ∫₀¹ 3x² dx?",
        ["1", "3", "1/3", "0"],
        "easy",
        "∫3x²dx = x³, evaluated 0→1 gives 1.",
    ),
    (
        "Merge Sort",
        "What is the worst-case time complexity of merge sort?",
        ["O(n log n)", "O(n²)", "O(n)", "O(log n)"],
        "easy",
        "Merge sort divides in half log n times and merges in O(n) per level.",
    ),
    (
        "Merge Sort",
        "Which property does merge sort have that quicksort lacks by default?",
        ["Stable ordering", "In-place sorting", "O(1) space", "Adaptive behavior"],
        "medium",
        "Merge sort is stable; standard in-place quicksort is not.",
    ),
    (
        "Quick Sort",
        "Quicksort's worst case occurs when:",
        [
            "The pivot is always the smallest or largest element",
            "The array is already sorted randomly",
            "There are many duplicate keys",
            "The array has odd length",
        ],
        "medium",
        "Unbalanced partitions (e.g. sorted input, first-element pivot) → O(n²).",
    ),
    (
        "Two Pointer Technique",
        "Two pointers on a sorted array can find a pair summing to a target in:",
        ["O(n)", "O(n²)", "O(n log n)", "O(log n)"],
        "easy",
        "Start at both ends and move pointers inward — one pass suffices.",
    ),
    (
        "Cycle Detection",
        "Floyd's cycle detection in a linked list uses:",
        [
            "A slow and a fast pointer",
            "A hash set of visited nodes",
            "Recursion with a stack",
            "Reversing the list",
        ],
        "medium",
        "If fast ever meets slow, a cycle exists — O(1) extra space.",
    ),
    (
        "BFS and DFS",
        "BFS on an unweighted graph finds:",
        [
            "The shortest path by edge count",
            "The minimum spanning tree",
            "The longest path",
            "Topological order",
        ],
        "easy",
        "BFS expands level by level, so the first discovery is the shortest hop count.",
    ),
    (
        "Binary Search Trees",
        "An inorder traversal of a BST yields:",
        [
            "Keys in ascending order",
            "Keys in descending order",
            "Level-order output",
            "Postorder output",
        ],
        "easy",
        "Left–root–right on a BST visits nodes sorted ascending.",
    ),
    (
        "Universal Gates",
        "Which gate alone can implement any Boolean function?",
        ["NAND", "AND", "OR", "XOR"],
        "easy",
        "NAND (and NOR) are universal: NOT, AND and OR all reduce to them.",
    ),
    (
        "De Morgan's Laws",
        "¬(A AND B) is equivalent to:",
        ["¬A OR ¬B", "¬A AND ¬B", "A OR B", "¬(A OR B)"],
        "easy",
        "De Morgan: complement of a product is the sum of complements.",
    ),
    (
        "Karnaugh Maps",
        "A K-map groups cells in powers of:",
        ["2", "3", "4", "10"],
        "medium",
        "Groups must be rectangular and sized 1, 2, 4, 8… cells.",
    ),
    (
        "Statics of Particles",
        "For a particle in equilibrium, the vector sum of forces must be:",
        ["Zero", "Equal to its weight", "Nonzero", "Constant"],
        "easy",
        "ΣF = 0 is the equilibrium condition for a particle.",
    ),
    (
        "Friction",
        "The maximum static friction force equals:",
        [
            "μs × normal force",
            "μk × normal force",
            "Weight of the body",
            "Applied force",
        ],
        "medium",
        "Static friction caps at μsN; beyond it the body slides.",
    ),
    (
        "Relational Model",
        "A primary key must be:",
        ["Unique and not null", "Only unique", "Only not null", "An integer"],
        "easy",
        "Primary keys uniquely identify tuples and may not contain NULLs.",
    ),
]

BADGES = [
    ("Contributor", "Had a question published in the bank"),
    ("First Steps", "Answered your first question"),
    ("Week Warrior", "7-day practice streak"),
    ("Sharp Shooter", "90% accuracy over 50 questions"),
    ("Marathoner", "30-day streak"),
    ("Bookworm", "Completed 5 chapters"),
    ("Exam Ready", "Finished a full mock exam"),
]

NOTIFICATIONS = [
    ("STREAK", "Your 3-day streak is going strong — keep it up!", None),
    ("BADGE", "You earned a new badge: Sharp Shooter", "/profile"),
    ("ANNOUNCEMENT", "New chapter added: Differential Equations in EM101", None),
    ("SYSTEM", "Your weekly summary is ready — 42 questions this week", None),
    ("REVIEW", "5 cards are due for spaced-repetition review", "/practice"),
    ("EXAM", "Entrance mock exam opens this Sunday at 10 AM", None),
    ("MATERIAL", "New study material uploaded for Structural Analysis", None),
    ("SYSTEM", "Don't forget to set your daily question goal", "/goals"),
]

NOTE_BODIES = [
    "Remember: distribute the minus sign before expanding brackets.",
    "Revise L'Hôpital cases — only 0/0 and ∞/∞ apply directly.",
    "Draw the free-body diagram first; it halves the confusion.",
    "Merge sort = stable; quicksort = faster in practice.",
    "NAND universality question shows up every year.",
    "Check units twice — marks lost on unit slips.",
]

COMMENT_BODIES = [
    "This explanation finally made it click for me.",
    "Can anyone share a shortcut for this type?",
    "The trick is in the sign convention — careful.",
    "Solved it by elimination. Option 3 is impossible dimensionally.",
    "This appeared in last year's entrance paper too.",
    "I keep making the same mistake here — any tips?",
    "Great question, the distractors are really well designed.",
    "Note: μ applies to the *normal* force, not weight on inclines.",
]
