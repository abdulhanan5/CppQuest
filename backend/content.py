"""C++ & OOP learning content: topics, quiz questions, and coding challenges.

Each topic node is placed on a 3D "learning galaxy" in the frontend using `orbit`
(ring index) and `slot` (position on the ring). Answers/expected output live here
on the server and are never sent to the client until an attempt is graded.
"""

TOPICS = [
    {
        "id": "basics",
        "title": "Variables, Types & I/O",
        "icon": "■",
        "color": "#6be3d0",
        "orbit": 0, "slot": 0,
        "blurb": "Every C++ program starts at main(). Declare variables with a type "
                 "(int, double, char, bool, std::string) and use std::cout / std::cin "
                 "for console I/O. Statements end with a semicolon.",
        "quiz": [
            {"key": "basics-q1", "prompt": "Which header provides std::cout and std::cin?",
             "options": ["<stdio.h>", "<iostream>", "<string>", "<conio.h>"],
             "answer": 1, "explain": "Stream I/O lives in <iostream>."},
            {"key": "basics-q2", "prompt": "What does this print?",
             "code": "int x = 7 / 2;\nstd::cout << x;",
             "options": ["3.5", "3", "4", "compile error"],
             "answer": 1, "explain": "int / int is integer division, so 7/2 == 3."},
            {"key": "basics-q3", "prompt": "Which line reads an integer from the user into n?",
             "options": ["std::cout >> n;", "std::cin << n;", "std::cin >> n;", "read(n);"],
             "answer": 2, "explain": "std::cin >> n extracts formatted input into n."},
        ],
        "challenges": [
            {"key": "basics-c1", "title": "Hello, C++!",
             "prompt": "Print exactly: Hello, C++!",
             "starter": "#include <iostream>\nint main() {\n    // your code here\n    return 0;\n}\n",
             "expected_stdout": "Hello, C++!", "stdin": ""},
        ],
    },
    {
        "id": "controlflow",
        "title": "Control Flow",
        "icon": "↺",
        "color": "#f2b34b",
        "orbit": 0, "slot": 1,
        "blurb": "Branch with if / else if / else and switch; repeat with for, while and "
                 "do-while. break exits a loop, continue skips to the next iteration.",
        "quiz": [
            {"key": "cf-q1", "prompt": "How many times does the body run?",
             "code": "for (int i = 0; i < 5; ++i) {\n    /* body */\n}",
             "options": ["4", "5", "6", "infinite"],
             "answer": 1, "explain": "i goes 0,1,2,3,4 — five iterations."},
            {"key": "cf-q2", "prompt": "Without break, what does a matching case do in a switch?",
             "options": ["Stops immediately", "Falls through to later cases",
                         "Throws an error", "Skips default only"],
             "answer": 1, "explain": "Execution falls through until a break or the switch ends."},
            {"key": "cf-q3", "prompt": "What is printed?",
             "code": "int n = 0;\nwhile (n < 3) { std::cout << n; ++n; }",
             "options": ["012", "123", "0123", "0 1 2"],
             "answer": 0, "explain": "Prints 0,1,2 with no separators, then n==3 stops the loop."},
        ],
        "challenges": [
            {"key": "cf-c1", "title": "Sum to N",
             "prompt": "Read an integer N from input and print the sum 1+2+...+N.",
             "starter": "#include <iostream>\nint main() {\n    int n;\n    std::cin >> n;\n    // your code here\n    return 0;\n}\n",
             "expected_stdout": "55", "stdin": "10"},
        ],
    },
    {
        "id": "functions",
        "title": "Functions & Recursion",
        "icon": "ƒ",
        "color": "#8b9cff",
        "orbit": 1, "slot": 0,
        "blurb": "Functions take typed parameters and return a value. C++ supports overloading "
                 "(same name, different parameters) and recursion (a function calling itself "
                 "toward a base case).",
        "quiz": [
            {"key": "fn-q1", "prompt": "What lets two functions share the name max()?",
             "options": ["Overriding", "Overloading", "Templating", "Inlining"],
             "answer": 1, "explain": "Overloading: same name, different parameter lists."},
            {"key": "fn-q2", "prompt": "What does f(4) return?",
             "code": "int f(int n) {\n    if (n <= 1) return 1;\n    return n * f(n - 1);\n}",
             "options": ["4", "10", "24", "stack overflow"],
             "answer": 2, "explain": "Factorial: 4*3*2*1 = 24."},
            {"key": "fn-q3", "prompt": "A recursive function without a reachable base case will...",
             "options": ["Return 0", "Loop forever / overflow the stack",
                         "Not compile", "Return garbage once"],
             "answer": 1, "explain": "No base case means infinite recursion until the stack overflows."},
        ],
        "challenges": [
            {"key": "fn-c1", "title": "Factorial",
             "prompt": "Read N and print N! (factorial). Assume N fits in a long long.",
             "starter": "#include <iostream>\nlong long fact(int n) {\n    // your code here\n}\nint main() {\n    int n; std::cin >> n;\n    std::cout << fact(n);\n}\n",
             "expected_stdout": "120", "stdin": "5"},
        ],
    },
    {
        "id": "pointers",
        "title": "Pointers & References",
        "icon": "➔",
        "color": "#ff8bd0",
        "orbit": 1, "slot": 1,
        "blurb": "A pointer stores an address; * dereferences it and & takes an address. A "
                 "reference is an alias for an existing variable. Both let functions modify "
                 "their caller's data.",
        "quiz": [
            {"key": "ptr-q1", "prompt": "What is printed?",
             "code": "int a = 5;\nint* p = &a;\n*p = 9;\nstd::cout << a;",
             "options": ["5", "9", "address of a", "compile error"],
             "answer": 1, "explain": "*p = 9 writes through the pointer to a, so a becomes 9."},
            {"key": "ptr-q2", "prompt": "What does & mean in `int& r = a;`?",
             "options": ["Address-of", "A reference (alias) to a", "Bitwise and", "A pointer to a"],
             "answer": 1, "explain": "In a declaration, T& names a reference bound to a."},
            {"key": "ptr-q3", "prompt": "Dereferencing a null pointer causes...",
             "options": ["A compile error", "Undefined behavior at runtime",
                         "It returns 0", "Nothing"],
             "answer": 1, "explain": "It's undefined behavior, typically a crash."},
        ],
        "challenges": [
            {"key": "ptr-c1", "title": "Swap by reference",
             "prompt": "Complete swap() so it exchanges its two arguments. Prints: 2 1",
             "starter": "#include <iostream>\nvoid swap(int& x, int& y) {\n    // your code here\n}\nint main() {\n    int a = 1, b = 2;\n    swap(a, b);\n    std::cout << a << ' ' << b;\n}\n",
             "expected_stdout": "2 1", "stdin": ""},
        ],
    },
    {
        "id": "classes",
        "title": "Classes & Objects",
        "icon": "◆",
        "color": "#6be3d0",
        "orbit": 2, "slot": 0,
        "blurb": "A class bundles data (members) with behavior (methods). Objects are instances "
                 "of a class. `public` members are accessible from outside; `private` members "
                 "are hidden — the heart of encapsulation.",
        "quiz": [
            {"key": "cls-q1", "prompt": "By default, members of a `class` are...",
             "options": ["public", "private", "protected", "static"],
             "answer": 1, "explain": "class members default to private; struct members default to public."},
            {"key": "cls-q2", "prompt": "How do you call method greet() on object p?",
             "options": ["greet(p);", "p->greet();", "p.greet();", "p::greet();"],
             "answer": 2, "explain": "Use the dot operator on an object: p.greet()."},
            {"key": "cls-q3", "prompt": "Encapsulation mainly means...",
             "options": ["Copying objects", "Hiding internal data behind a public interface",
                         "Running code faster", "Inheriting from a base class"],
             "answer": 1, "explain": "Keep data private and expose controlled public methods."},
        ],
        "challenges": [
            {"key": "cls-c1", "title": "Counter class",
             "prompt": "Give Counter an inc() that adds 1 and value() that returns the count. Prints: 3",
             "starter": "#include <iostream>\nclass Counter {\n    int c = 0;\npublic:\n    void inc() { /* your code */ }\n    int value() { /* your code */ }\n};\nint main() {\n    Counter k; k.inc(); k.inc(); k.inc();\n    std::cout << k.value();\n}\n",
             "expected_stdout": "3", "stdin": ""},
        ],
    },
    {
        "id": "ctor",
        "title": "Constructors & Destructors",
        "icon": "⚙",
        "color": "#f2b34b",
        "orbit": 2, "slot": 1,
        "blurb": "A constructor runs when an object is created and initializes its members "
                 "(often via an initializer list). A destructor (~Class) runs when the object "
                 "is destroyed — the place to release resources.",
        "quiz": [
            {"key": "ctor-q1", "prompt": "When does a constructor run?",
             "options": ["When the object is destroyed", "When the object is created",
                         "Only if you call it by name", "Once per program"],
             "answer": 1, "explain": "The constructor runs at object creation."},
            {"key": "ctor-q2", "prompt": "What is the destructor for class Widget named?",
             "options": ["Widget()", "~Widget()", "delete Widget()", "Widget::free()"],
             "answer": 1, "explain": "A destructor is ~ClassName with no parameters."},
            {"key": "ctor-q3", "prompt": "What does the initializer list `: x(a)` do?",
             "code": "struct P { int x; P(int a) : x(a) {} };",
             "options": ["Assigns x after construction", "Initializes x directly during construction",
                         "Declares a new x", "Nothing"],
             "answer": 1, "explain": "Member initializer lists construct members directly, before the body runs."},
        ],
        "challenges": [
            {"key": "ctor-c1", "title": "Point constructor",
             "prompt": "Complete Point's constructor to store x and y. Prints: 3,4",
             "starter": "#include <iostream>\nclass Point {\n    int x, y;\npublic:\n    Point(int a, int b) /* your code */ {}\n    void print() { std::cout << x << ',' << y; }\n};\nint main() {\n    Point p(3, 4); p.print();\n}\n",
             "expected_stdout": "3,4", "stdin": ""},
        ],
    },
    {
        "id": "inheritance",
        "title": "Inheritance",
        "icon": "⇪",
        "color": "#8b9cff",
        "orbit": 3, "slot": 0,
        "blurb": "A derived class inherits members from a base class and can add or specialize "
                 "behavior. `class Dog : public Animal` means Dog is-an Animal and reuses its "
                 "public interface.",
        "quiz": [
            {"key": "inh-q1", "prompt": "In `class Dog : public Animal`, Animal is the...",
             "options": ["Derived class", "Base class", "Interface only", "Friend class"],
             "answer": 1, "explain": "Animal is the base; Dog is the derived class."},
            {"key": "inh-q2", "prompt": "Which specifier lets derived classes use a member but hides it from outside code?",
             "options": ["public", "private", "protected", "static"],
             "answer": 2, "explain": "protected members are visible to derived classes but not to unrelated code."},
            {"key": "inh-q3", "prompt": "Public inheritance models which relationship?",
             "options": ["has-a", "is-a", "uses-a", "made-of"],
             "answer": 1, "explain": "Public inheritance models an is-a relationship."},
        ],
        "challenges": [
            {"key": "inh-c1", "title": "Extend a base class",
             "prompt": "Make Dog inherit from Animal so it can call speak(). Prints: I am an animal",
             "starter": "#include <iostream>\nclass Animal {\npublic:\n    void speak() { std::cout << \"I am an animal\"; }\n};\n// make Dog inherit from Animal\nclass Dog /* your code */ {\n};\nint main() {\n    Dog d; d.speak();\n}\n",
             "expected_stdout": "I am an animal", "stdin": ""},
        ],
    },
    {
        "id": "polymorphism",
        "title": "Polymorphism & virtual",
        "icon": "✦",
        "color": "#ff8bd0",
        "orbit": 3, "slot": 1,
        "blurb": "Mark a base method `virtual` so a call through a base pointer/reference runs the "
                 "derived override — dynamic dispatch. A `= 0` pure virtual makes the class "
                 "abstract, defining an interface others must implement.",
        "quiz": [
            {"key": "poly-q1", "prompt": "What keyword enables runtime overriding via a base pointer?",
             "options": ["static", "virtual", "inline", "friend"],
             "answer": 1, "explain": "virtual enables dynamic dispatch to the derived override."},
            {"key": "poly-q2", "prompt": "What does `virtual void area() = 0;` create?",
             "options": ["A default method", "A pure virtual (abstract) method",
                         "A static method", "A constructor"],
             "answer": 1, "explain": "= 0 makes it pure virtual, so the class becomes abstract."},
            {"key": "poly-q3", "prompt": "What prints, given Shape* s = new Circle; s->name();?",
             "code": "struct Shape { virtual void name(){ std::cout<<\"shape\"; } };\nstruct Circle: Shape { void name() override { std::cout<<\"circle\"; } };",
             "options": ["shape", "circle", "shapecircle", "compile error"],
             "answer": 1, "explain": "Because name() is virtual, the Circle override runs: circle."},
        ],
        "challenges": [
            {"key": "poly-c1", "title": "Override speak()",
             "prompt": "Override speak() in Cat so the base pointer prints: Meow",
             "starter": "#include <iostream>\nstruct Animal {\n    virtual void speak() { std::cout << \"...\"; }\n};\nstruct Cat : Animal {\n    // override speak() to print Meow\n};\nint main() {\n    Animal* a = new Cat();\n    a->speak();\n    delete a;\n}\n",
             "expected_stdout": "Meow", "stdin": ""},
        ],
    },
]


# ---- lookup helpers --------------------------------------------------------

def _index():
    topics, quizzes, challenges = {}, {}, {}
    for t in TOPICS:
        topics[t["id"]] = t
        for q in t.get("quiz", []):
            quizzes[q["key"]] = {**q, "topic_id": t["id"]}
        for c in t.get("challenges", []):
            challenges[c["key"]] = {**c, "topic_id": t["id"]}
    return topics, quizzes, challenges


TOPIC_BY_ID, QUIZ_BY_KEY, CHALLENGE_BY_KEY = _index()

for _t in TOPICS:
    _t["item_count"] = len(_t.get("quiz", [])) + len(_t.get("challenges", []))

TOTAL_ITEMS = sum(t["item_count"] for t in TOPICS)


def public_topics():
    """Topic metadata safe to send to the client (no answers / expected output)."""
    out = []
    for t in TOPICS:
        out.append({
            "id": t["id"], "title": t["title"], "icon": t["icon"], "color": t["color"],
            "orbit": t["orbit"], "slot": t["slot"], "blurb": t["blurb"],
            "item_count": t["item_count"],
            "quiz": [
                {"key": q["key"], "prompt": q["prompt"], "code": q.get("code"),
                 "options": q["options"]}
                for q in t.get("quiz", [])
            ],
            "challenges": [
                {"key": c["key"], "title": c["title"], "prompt": c["prompt"],
                 "starter": c["starter"], "stdin": c.get("stdin", "")}
                for c in t.get("challenges", [])
            ],
        })
    return out

