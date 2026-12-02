"""IOE's official BE/B.Arch entrance syllabus for admission year 2083."""

SYLLABUS_SOURCE = (
    "https://admission.ioe.edu.np/be/2083/public/download-notice-document/4"
)
PROGRAMS_SOURCE = "https://admission.ioe.edu.np/be/2083/public/seat-details"

PROGRAMS = (
    ("CIVIL", "Civil Engineering"),
    ("ARCH", "Architecture"),
    ("ELEC", "Electrical Engineering"),
    ("ECE", "Electronics Communication & Information Engineering"),
    ("MECH", "Mechanical Engineering"),
    ("COMP", "Computer Engineering"),
    ("AERO", "Aerospace Engineering"),
    ("AGRI", "Agriculture Engineering"),
    ("INDU", "Industrial Engineering"),
    ("GEOM", "Geomatics Engineering"),
    ("AUTO", "Automobile Engineering"),
    ("CHE", "Chemical Engineering"),
)

SUBJECTS = (
    {
        "code": "IOE-MATH",
        "name": "Mathematics",
        "marks": 50,
        "chapters": (
            (
                "Set, Logic and Functions",
                (
                    (
                        "Set, real number system, intervals, absolute value, logic, "
                        "connectives and laws of logic"
                    ),
                    "Functions: types, inverse and composite functions",
                ),
            ),
            (
                "Algebra",
                (
                    "Matrices and determinants",
                    "Complex numbers and polynomial equations",
                    "Sequence and series; permutation and combination",
                    "Binomial theorem; exponential and logarithmic series",
                ),
            ),
            (
                "Trigonometry",
                (
                    "Trigonometric equations and general values",
                    "Inverse trigonometric functions and principal values",
                    "Properties and solution of triangles",
                ),
            ),
            (
                "Coordinate Geometry",
                (
                    "Straight lines and pairs of lines",
                    "Circles, tangents and normals",
                    "Conic sections: parabola, ellipse and hyperbola",
                    "Coordinates in space and equations of planes",
                ),
            ),
            (
                "Calculus",
                (
                    "Limits, continuity, indeterminate forms and L'Hospital's rule",
                    "Derivatives and applications",
                    "Integration and applications of definite integrals",
                    "First-order, first-degree differential equations",
                ),
            ),
            (
                "Vectors and their Products",
                (
                    "Vectors in plane and space; linear combinations and dependence",
                    "Scalar, vector and scalar triple products",
                ),
            ),
            (
                "Statistics and Probability",
                (
                    "Measures of location and dispersion",
                    "Correlation and regression",
                    (
                        "Probability rules, conditional probability, Bayes' theorem "
                        "and binomial distribution"
                    ),
                ),
            ),
        ),
    },
    {
        "code": "IOE-PHYS",
        "name": "Physics",
        "marks": 40,
        "chapters": (
            (
                "Mechanics",
                (
                    "Physical quantities, vectors and kinematics",
                    "Newton's laws of motion and friction",
                    "Work, energy and power",
                    ("Circular motion, gravitation and simple harmonic motion"),
                    "Rotational dynamics",
                    "Elasticity",
                    "Fluid mechanics",
                ),
            ),
            (
                "Heat and Thermodynamics",
                (
                    "Temperature and quantity of heat",
                    "Thermal expansion",
                    "Transfer of heat",
                    "Thermal properties of matter",
                    "Laws of thermodynamics",
                ),
            ),
            (
                "Geometric and Physical Optics",
                (
                    "Reflection",
                    "Refraction",
                    "Dispersion",
                    "Nature and propagation of light",
                    "Interference",
                    "Diffraction",
                    "Polarization",
                ),
            ),
            (
                "Waves and Sound",
                (
                    "Wave motion",
                    "Mechanical waves",
                    "Waves in pipes and strings",
                    "Acoustic phenomena",
                ),
            ),
            (
                "Electricity and Magnetism",
                (
                    "Electrostatics",
                    "DC circuits",
                    "Thermoelectric effect",
                    "Magnetic effect",
                    "Magnetic properties of matter",
                    "Electromagnetic induction",
                    "Alternating currents",
                ),
            ),
            (
                "Modern Physics",
                (
                    "Electrons",
                    "Photons and quantization of energy",
                    "Solids and semiconductor devices",
                    "Radioactivity and nuclear reactions",
                    "Particle physics",
                    "Universe",
                    "Seismology",
                    "Telecommunication",
                    "Environment",
                    "New technology and materials",
                ),
            ),
        ),
    },
    {
        "code": "IOE-CHEM",
        "name": "Chemistry",
        "marks": 30,
        "chapters": (
            (
                "Physical Chemistry",
                (
                    "Chemical arithmetic and stoichiometry",
                    "States of matter",
                    "Atomic structure and periodic classification of elements",
                    "Oxidation, reduction and equilibrium",
                    "Volumetric analysis",
                    "Ionic equilibrium, acids, bases and salts",
                    "Electrochemistry",
                    (
                        "Energetics, chemical kinetics, chemical bonding and "
                        "molecular shapes"
                    ),
                ),
            ),
            (
                "Inorganic Chemistry",
                (
                    "Non-metals and their compounds",
                    "Metals and metallurgical principles",
                    "Extraction of metals and iron compounds",
                ),
            ),
            (
                "Organic Chemistry",
                (
                    (
                        "Fundamental principles, purification, nomenclature, "
                        "isomerism and reaction mechanisms"
                    ),
                    "Hydrocarbons: alkanes, alkenes, alkynes and aromatic hydrocarbons",
                    "Haloalkanes and haloarenes",
                    "Alcohols, phenols and ethers",
                    "Aldehydes, ketones, carboxylic acids and derivatives",
                    "Nitro compounds and amines",
                ),
            ),
        ),
    },
    {
        "code": "IOE-ENGL",
        "name": "English",
        "marks": 20,
        "chapters": (
            (
                "Grammar I",
                (
                    "Sequence of tense and concord/agreement",
                    "Direct and indirect speech",
                    "Kinds and transformation of sentences",
                ),
            ),
            (
                "Grammar II",
                (
                    "Grammatical patterns and conditional sentences",
                    "Parts of speech; active and passive voice",
                    "Infinitives, gerunds and participles",
                    "Punctuation and prepositions",
                    "Vocabulary",
                    "Idiomatic expressions",
                ),
            ),
            (
                "Phonetics",
                (
                    "Phonemes: vowels and consonants",
                    "Syllables and word/sentence stress",
                ),
            ),
            (
                "Comprehension",
                ("Reading passages, including general and technical English",),
            ),
        ),
    },
)
