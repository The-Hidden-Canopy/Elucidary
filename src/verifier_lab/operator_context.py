"""Session-local operator learning preferences, not an identity or capability grant."""
from dataclasses import dataclass

_LEVELS={"novice":"beginner","intermediate":"explore","advanced":"technical"}
_GOALS={"learn syntax","understand architecture","interpret measurements","review evidence"}
_STYLES={"step by step","concise","worked examples"}
_LANGUAGES={"python","javascript","typescript","c","cpp","cuda","csharp","rust","go","java","other"}
_ALIASES={"c++":"cpp","c#":"csharp","js":"javascript","ts":"typescript","tsx":"typescript","jsx":"javascript","cu":"cuda"}

@dataclass(frozen=True)
class OperatorContext:
    experience:str
    languages:tuple[str,...]
    goal:str
    style:str

    @classmethod
    def create(cls,experience,languages,goal,style):
        tokens=tuple(dict.fromkeys(_ALIASES.get(x.strip().lower(),x.strip().lower())
                                    for x in languages.split(",") if x.strip()))
        if experience not in _LEVELS or goal not in _GOALS or style not in _STYLES or any(x not in _LANGUAGES for x in tokens):
            raise ValueError("Choose an experience, goal, style and supported comma-separated language names.")
        return cls(experience,tokens,goal,style)

    def level(self, language=None):
        level=_LEVELS[self.experience]
        if language and _ALIASES.get(language.lower(),language.lower()) not in self.languages:
            return {"technical":"explore","explore":"beginner","beginner":"beginner"}[level]
        return level

    def guidance(self, language=None):
        goal={
            "learn syntax":"Start with the written declaration and compare it with a small example.",
            "understand architecture":"Locate the selected item and compare its documented role with neighboring components.",
            "interpret measurements":"Separate observed measurements from conclusions; compare like-for-like workload receipts.",
            "review evidence":"Check the source revision, citations, missing evidence and alternative interpretations.",
        }[self.goal]
        style={
            "step by step":"Read one cited observation at a time; explain it back before moving on.",
            "concise":"Focus on the important evidence and unresolved question first.",
            "worked examples":"Use a small ordinary example to illustrate the concept; distinguish examples from observations.",
        }[self.style]
        unknown=bool(language and _ALIASES.get(language.lower(),language.lower()) not in self.languages)
        return {"experience":self.experience,"known_languages":list(self.languages),
                "effective_level":self.level(language),"goal":self.goal,"style":self.style,
                "language_familiarity":"not declared" if unknown else "declared" if language else "not applicable",
                "guidance":[goal,style]+(["Introduce this language's terminology before advanced detail."] if unknown else [])}
