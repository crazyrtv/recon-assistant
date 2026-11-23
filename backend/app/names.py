"""Realistic (invented) donor names for synthetic and demo data - deterministic, one unique name per donor number."""
FIRST = ["Olivia", "Liam", "Emma", "Noah", "Charlotte", "Ethan", "Amelia", "Lucas", "Sophie", "Benjamin", "Chloé", "Mateo", "Aisha", "Arjun",
         "Mei", "Kenji", "Fatima", "Omar", "Priya", "Rohan", "Grace", "Daniel", "Isabelle", "Gabriel", "Hannah", "Samuel", "Zoe", "Elijah",
         "Nadia", "Tariq", "Leila", "Marcus", "Ananya", "Wei", "Yuki", "Diego", "Camila", "Jonah", "Ruth", "Simon", "Thea", "Malik",
         "Ingrid", "Tomás", "Aroha", "Kwame", "Esther", "Hugo", "Naomi", "Rafael", "Sienna", "Ibrahim", "Jasmine", "Felix", "Clara", "Ravi",
         "Elena", "Owen", "Beatrice", "Kai"]
LAST = ["Tremblay", "Gagnon", "Roy", "Côté", "Bouchard", "Gauthier", "Morin", "Lavoie", "Fortin", "Gagné", "Smith", "Brown", "Wilson",
        "MacDonald", "Campbell", "Anderson", "Patel", "Singh", "Nguyen", "Chen", "Wong", "Li", "Kim", "Park", "Okafor", "Mensah", "Haddad",
        "Khan", "Ahmed", "Rodriguez", "Silva", "Kowalski", "Novak", "Murphy", "O'Brien", "Fraser", "Thompson", "Martin", "Leblanc", "Bergeron",
        "Pelletier", "Ross", "Stewart", "Grant", "Reid", "Douglas", "Sato", "Tanaka", "Ivanova", "Rossi", "Romano", "Dubois", "Lindqvist",
        "Andersen", "Moreau", "Ibarra", "Castillo", "Mukherjee", "Sharma", "Bianchi"]


def donor_name(n: int) -> str:
    n = int(n)
    first, last = FIRST[n % len(FIRST)], LAST[(n // len(FIRST)) % len(LAST)]
    extra = n // (len(FIRST) * len(LAST))
    return f"{first} {chr(65 + extra % 26)}. {last}" if extra else f"{first} {last}"
