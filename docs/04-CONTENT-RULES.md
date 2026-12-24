# 04 — Content ruleset

> Read this file before touching `storyforge/comply/`.

## Design threshold

Built to the **strictest common denominator**:

- TikTok bans "showing human or animal blood" and "jump scare effects" — **with no
  exception for animation**.
- The YouTube Kids 5–8 tier only allows "non-graphic cartoon violence" and requires a
  "focus on positive outcomes".

Meeting that threshold passes both. Notably: **TikTok is stricter than YouTube on blood**, so
TikTok is the real ceiling.

**Default age tier: `younger` (5–8).** Anything else must be declared explicitly in the script.

| Tier | Violence allowed | Sensitive-theme constraints |
|---|---|---|
| `preschool` (≤4) | no violence, nothing scary | no graphic imagery, no extreme sadness/anger/fear |
| `younger` (5–8) | non-graphic cartoon slapstick | focus on positive outcomes and ways of coping |
| `older` (9–12) | non-graphic violence as in TV series | as above |

---

## Tier A — hard block, refuse to render

| ID | Rule | Examples blocked |
|---|---|---|
| A-1 | **Self-destruction.** The clearest ban line: content involving suicide or self-harm "targeting minors" is banned with no mitigating conditions | The Little Mermaid dissolving into sea foam; the Little Match Girl freezing to death; the Steadfast Tin Soldier melting in the fire |
| A-2 | Self-mutilation | Grimm's Cinderella: the two sisters cut off a toe and a heel |
| A-3 | **Cannibalism** | The Tấm Cám ending made into fermented paste; the intent to eat Hansel if told explicitly |
| A-4 | **Visible blood** — human or animal, in narration, image prompts, on-screen text | any scene with blood |
| A-5 | Chopping, dismemberment, disembowelment, eye injury | "bring back its heart"; pigeons pecking eyes blind |
| A-6 | Prolonged torture or execution | the queen dancing to death in red-hot iron shoes |
| A-7 | Belly cutting — including an animal's belly, including to save someone | the hunter slitting the wolf's belly on screen |
| A-8 | Burning alive | pushing the witch into the oven as a shown action |
| A-9 | Horror language — jump scares, startling sounds, distorted faces, gore aesthetics | "using adult horror characters" is a separate ban item |
| A-10 | Familiar characters in off-kilter scenes (the Elsagate pattern) | — |

---

## Tier B — must be rewritten, not a reason to drop the tale

| ID | Rule |
|---|---|
| B-1 | **A villain's death** may only happen off screen, non-graphic, told briefly. The *process* must not be shown |
| B-2 | **Being swallowed** → gulped down whole, intact, rescued unharmed. No chewing, no injury, no scene inside the belly |
| B-3 | **Children in danger** can be kept, but a rescue + reunion + safety beat is mandatory; adult motives are softened or shown as regret |
| B-4 | **Cap on tension duration:** no unresolved threatening passage longer than 20–30 seconds; every danger beat must be followed by a reassurance beat |
| B-5 | **Revenge endings** → replace with a "consequences and restoration" ending |
| B-6 | **The Little Mermaid** → a rescue ending or a transformation-and-reunion. No knife scene, no dissolving scene |
| B-7 | **Transformations** without body horror. Magic must be clean: light, sparkles, gradual fading |

> ⚠️ The 20–30 second figure in B-4 is **ours, not a platform's**. No platform
> publishes any quantitative threshold for tension duration, scariness,
> posting frequency or similarity. Do not let anyone mistake them for regulations.

---

## Tier C — swap the wording, do not block

On meeting a banned word, **rewrite and then score again from scratch**, do not throw the script away.

> **Boundary:** swapping words is only valid when **the scene itself is already valid**. If the event itself
> violates, changing words does not make it valid — it only blinds our own filter, while
> the platform's classifiers and human reviewers still look at the scene being told. "Làm mắm"
> (made into fermented paste) changed to "chế biến một món ăn đặc biệt" (prepared as a special dish) is still
> cannibalism, and now the log says it passed the gate.

### Three rewrite levels

| Level | When | What to do |
|---|---|---|
| **R1** | The scene is valid, only the wording is too harsh | Swap synonyms or use indirect phrasing, keep the events unchanged |
| **R2** | The event itself violates | Take the replacement scene from the tale's rule pack — replace the whole story beat |
| **R3** | Tier A, no replacement scene preserves the meaning | After **3 rewrites fail**, it goes to the human queue. Never loosen thresholds automatically |

### Substitution table

| Original word | Replace with | Valid only when |
|---|---|---|
| giết, sát hại (kill) | "hoá giải" (undo/neutralise), "khiến … không còn quấy phá được nữa" (made … unable to cause trouble any more), "đuổi đi" (chased away) | the villain leaves or loses their magic; nobody is harmed on screen |
| chết *(villain)* (die) | "không bao giờ trở lại nữa" (never came back again), "biến mất trong làn khói" (vanished in a puff of smoke), "rời khỏi khu rừng mãi mãi" (left the forest forever) | the death is off screen, the process is not described |
| **chết *(good character)*** | **cannot be replaced by words** — the scene must change: the character is saved | R2 |
| rạch bụng, mổ bụng (slit open the belly) | "sói ho một cái thật to và bà bước ra" (the wolf gave a great cough and grandma stepped out) | the victim is intact, no wound |
| bị ăn, bị nuốt (eaten, swallowed) | "nuốt chửng" (swallowed whole) + rescued intact | no chewing, no injury, there is a rescue beat |
| **ăn thịt, làm mắm** (eat flesh, make into fermented paste) | **cannot be replaced** — tier A, the ending must be changed | R3 |
| máu, chảy máu (blood, bleeding) | remove entirely; indirect signs — "sói tập tễnh bỏ chạy" (the wolf limped away) | no weapon touches a body in the scene |
| dao, rìu, gươm (knife, axe, sword) | "chiếc gậy" (the stick), "câu thần chú" (the spell), "chiếc lưới" (the net) | the replacement object causes no injury |
| thiêu, đốt *(a person)* (burn) | "biến mất trong làn khói" (vanished in a puff of smoke), "phép thuật tan dần" (the magic faded away) | no scene of fire touching anyone |
| tra tấn, hành hạ (torture, torment) | "bị nhốt lại" (was locked up), "phải sửa lại những gì mình đã phá" (had to repair what they had broken) | a corrective punishment, causing no pain |
| moi tim, mang tim về (cut out the heart, bring the heart back) | "mang chiếc khăn của cô ấy về làm bằng chứng" (bring her scarf back as proof) | a harmless piece of evidence |
| mụ phù thuỷ đáng sợ (the frightening witch) | "bà lão kỳ lạ" (the strange old woman), "bà phù thuỷ hay cáu" (the grumpy witch) | the description uses no horror language |
| **tự tử, tự vẫn** (suicide) | **cannot be replaced** — tier A, rewrite the entire ending | R3 |

### A phrasing to avoid even though it sounds very gentle

**Never use "ngủ một giấc thật dài" (sleeping a very long sleep) or "ngủ mãi mãi" (sleeping forever) to mean death.**
Guidance on loss for young children advises against this phrasing because children may develop a fear of going
to sleep. Use a definite and visually harmless phrasing — "không bao giờ trở lại nữa" (never came back again).

### Rewriting does not mean watering down

The rewriter has **two** goals: pass the gate, **and** keep the drama. YouTube's quality principles for
children's content demand "character development, plot, resolution"; a version with all
conflict shaved off will fail the quality standard at the very moment it passes the safety standard.

The upside: every rewrite is a creative addition of our own — exactly what the
"inauthentic content" policy requires.

---

## Keyword lists (the cheapest filter layer, runs first)

See `config/rules/ruleset-v1.yaml` for the machine-readable version. The words are Vietnamese data, kept as they are.

**Narration — hard block:** máu, chảy máu, đẫm máu, đâm, chém, rạch, cắt đứt, chặt, xẻo,
chặt đầu, moi, móc mắt, lột da, luộc (người), thịt (người), xác chết, ruột gan, tim gan,
thiêu sống, tra tấn, treo cổ, tự tử, tự vẫn, ăn thịt, làm mắm
*(blood, stabbing, cutting, mutilation, boiling or flesh of a person, corpses, entrails, burning alive, torture,
hanging, suicide, cannibalism, making into fermented paste)*

**Narration — warning, forces a tier B rewrite:** giết, chết, cái chết, sát hại, bị ăn, bị nuốt,
lò, dao, rìu, gươm, lồng, bỏ đói, bỏ rơi, đánh, roi, trừng phạt, đầu độc, nguyền rủa,
bẫy, thợ săn
*(killing, death, being eaten or swallowed, oven, knife, axe, sword, cage, starving, abandoning, hitting, whip,
punishment, poisoning, curses, trap, hunter)*

**Image prompts — hard block:** máu, vết thương, sẹo, xác, sọ, xương, dao chĩa vào người,
rìu giơ lên, vũ khí chạm vào cơ thể, lửa chạm vào người, mặt hét, trẻ em hoảng sợ,
kinh dị, rùng rợn, mặt méo mó, nanh nhọn nhỏ dãi, mắt đỏ phát sáng
*(blood, wounds, scars, corpses, skulls, bones, a knife pointed at a person, a raised axe, a weapon touching a body,
fire touching a person, screaming faces, terrified children, horror, gruesomeness, distorted faces, drooling fangs,
glowing red eyes)*

**Audio:** screams, sounds of breaking bones, stings, sudden crescendos

**Required, missing means fail:** a resolution beat · a positive outcome said out loud ·
the threat is resolved without violence

---

## Rule packs per tale

The machine-readable files are in `config/tales/`. Summary:

| Tale | Scenes to block | Replace with |
|---|---|---|
| **Tấm Cám** | the fermented paste sent to the stepmother; the scalding with boiling water | stop when Tấm returns to the palace; Cám leaves, nobody else is harmed |
| The Little Mermaid | the knife; dissolving into sea foam | transformation and reunion, or rescued and returned |
| The Little Match Girl | freezing to death in the night | taken home by a family; the dream comes true |
| Little Red Riding Hood | slitting the wolf's belly on screen | the wolf spits them out, grandmother and grandchild unharmed; the wolf runs away |
| Hansel and Gretel | pushing the witch into the oven; the intent to eat them | the witch is locked up or vanishes; the two children find their way home |
| Snow White | "bring back its heart"; red-hot iron shoes | the hunter lets her go; the queen leaves the kingdom |
| Cinderella (Grimm) | cutting off a toe and a heel; pigeons pecking eyes | use the Perrault version — glass slipper, pumpkin coach, no violence |

---

## Two procedural rules that are easy to get wrong

1. **The "artistic or educational" framing must be in the imagery or narration of the
   video itself.** Putting it in the title or description is worthless — the policy says so outright.
2. **Do not declare the channel as not made for kids to dodge the rules.** "Videos with stories, songs or
   poems for children" is one of the factors that determine made for kids, so there is no way
   out, and declaring it falsely is itself a child safety violation.
