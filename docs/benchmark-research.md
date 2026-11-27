# Benchmark research — what the top science channels do (27 Nov 2026)

Data pulled with the YouTube Data API (`scripts/research_channels.py`): channel totals, each channel's 15 most-viewed videos, its most-viewed Shorts and its 15 latest uploads. Re-run it on the first run of each month and refresh this file.

## 1. The channels in numbers

| Channel | Subscribers | Total views | Videos | Latest 15 uploads | Median views (latest 15) |
|---|---|---|---|---|---|
| Kurzgesagt – In a Nutshell | 25.8M | 4.03B | 403 | 10 Shorts (70–85 s) + 14-min films | 1.08M |
| Veritasium | 21.5M | 4.79B | 555 | 11 Shorts (64–100 s) + 28–39-min films | 1.48M |
| NileRed | 11.0M | 4.77B | 402 | 13 Shorts (1–3 min) + rare 55–90-min epics | 7.57M |
| What If | 9.0M | 1.78B | 1,728 | 11 Shorts (~3 min) + 22–137-min compilations | 48K |
| Anton Petrov | 1.7M | 0.62B | 4,574 | daily 13–17-min news, no Shorts | 350K |

**Takeaways**
- The three biggest channels now post mostly **Shorts** (10–13 of their last 15 uploads), with fewer, bigger long films in between. Our 3 Shorts a day plus 3 long-forms a week follows the same shape.
- **Volume alone doesn't win.** What If has 4× Kurzgesagt's video count but only 48K median views on recent uploads, and its recent titles are stuffed with hashtags. Quality of the idea beats quantity.
- **Kurzgesagt's and Veritasium's newest long films** (14–39 min) reach 5–9M views within weeks; their best Shorts reach 13–64M.

## 2. What goes viral

**Kurzgesagt** (top Shorts 13–20M): *The Deadly Power of a Coin-Sized Black Hole* · *Something in Your Kitchen Emits Antimatter* · *How Tiny Can a Black Hole Be?* · *Earth as a Cube – What Would It Look Like?* · *How to Cut a Sandwich Perfectly – With Science*.
Long: *The Largest Star in the Universe – Size Comparison* (35.9M) · *What If We Detonated All Nuclear Bombs at Once?* (33M) · *Black Holes Explained – From Birth to Death* (29.9M).
→ **An everyday object meets a cosmic extreme** (coin + black hole, kitchen + antimatter), and **size comparisons**.

**Veritasium** (top Shorts 33–64M): *I waterproofed myself with aerogel!* · *Falling ladders – why does this happen?* · *Can you swim in shade balls?* · *The real science of black holes*.
Long: *Why Are 96,000,000 Black Balls on This Reservoir?* (113M) · *The Simplest Math Problem No One Can Solve* (46.8M) · *Scientists Said This Wave Was Impossible* (8.1M in 2 days) · *Randomness is a lie. Let me explain* (4.8M in 9 days).
→ **A strange real thing plus a "why"**, an exact big number, or **"experts said it was impossible."**

**NileRed** (top Shorts 93–310M): *Bromine is scary* (310M) · *I accidentally killed this magnet* (192M) · *This ice cube is too heavy* (181M) · *Making a block of perfectly clear ice* (128M).
→ **Three to five words: an object plus a feeling** (scary, too heavy, accidentally killed). No questions, no numbers. The picture does the work.

**What If** (top Shorts 17–51M): *What If Earth Was Shaped Like a Donut?* (51M, only 15 s) · *What If Your Skin was Bulletproof?* · *What If We Killed All Mosquitoes?* · *What If a Marshmallow Hit the Earth at the Speed of Light?*
→ **"What If" + one absurd but concrete change to something familiar.** 80% of their top titles start with "What If."

**Anton Petrov** (top 2–5M): *Shocking Confirmation That Liquid Water Is Two Separate Substances* · *Living Organisms Are Starting to Consume Plastic Waste* · *Animals in Chornobyl Aren't Mutating, Something Stranger Is Happening*.
→ **Fresh research news, framed as a reveal** ("finally confirmed", "something stranger is happening").

## 3. Title rules for Cosmic Frontier Science
Top-video titles average 41–49 characters and 7–10 words (NileRed: 27 characters). Pick one formula per video:
1. **Everyday × cosmic extreme:** "What a Spoonful of Neutron Star Would Do to Earth", "The Black Hole the Size of a Coin".
2. **What If + concrete change:** "What If Ice Sank Instead of Floating?", "What If the Moon Disappeared Tonight?"
3. **Impossible / shouldn't exist:** "Why the Sun Shouldn't Be Shining at All", "Scientists Said This Planet Couldn't Exist".
4. **Exact big number + why:** "Why 99.9999999% of You Is Empty Space".
5. **Object + feeling (NileRed style, for visual Shorts):** "This Star Is Too Big to Exist".
6. **Reveal of fresh news (Anton style, for news Shorts):** "James Webb Just Found Something That Breaks the Rules".

Do: 35–55 characters, one clear promise the video pays off in the first 5 seconds, plain words.
Don't: hashtags in the title, more than one ALL-CAPS word, vague teasers ("You won't believe…") with no concrete object.

## 4. Hooks and scripts (what their openings do)
- **Restate the title as a shock in the first sentence** (Kurzgesagt opens Shorts with the punchline question; NileRed opens on the scary thing itself).
- **Concrete object first, science second:** a coin, a sandwich, an ice cube, a reservoir of black balls. Then the physics.
- **A size comparison or scale jump** in long-forms (Kurzgesagt's most-repeated winner).
- **Experts were wrong / it was thought impossible** as a mid-video re-hook (Veritasium).
- Shorts that loop: end on a line that flows back into the title question (What If's 15 s donut Short is a loop).

## 5. Descriptions
- **Shorts:** the leaders write 1–3 short, human sentences that add one extra fact or a joke, then hashtags (Kurzgesagt: "We're back answering questions that no one has asked. You're welcome."). Ours keep the master plan's 2 paragraphs, but **the first sentence must be a punchy hook in plain words** (it shows above the fold), then 4–7 hashtags.
- **Long-form:** the first two lines restate the hook. Then the explanation, **chapters** (Anton Petrov uses them on 87% of top videos) and a **"Sources:" list** (Kurzgesagt 60%, Veritasium 47%) with the links we used to fact-check. This builds trust and helps search.
- Tags matter little (Veritasium uses 3; Kurzgesagt ~30, mostly misspellings of its name). Keep 15, starting with the exact topic phrase people search.

## 6. Thumbnails (long-form and compilations)
- **Kurzgesagt:** bright illustration, 1–3 huge words ("DEEP SEA NUKE", "LARGEST STAR → OUR SUN"), one focal object.
- **Veritasium:** a real object as the hero, little text ("This shouldn't exist.", "EASY / EASY / ALMOST IMPOSSIBLE"), red arrows.
- **NileRed:** no text, an extreme close-up of the substance.
- **What If:** a dramatic scene, condensed caps text bottom-left, side-by-side comparisons ("VENUS | NEPTUNE").
- **Anton Petrov:** a face plus a two-line caption ("IT'S FINALLY CONFIRMED…").
→ **Ours:** one striking focal visual, 2–4 huge words with one word in gold, high contrast, our navy/cyan frame. Use a comparison layout (A vs B) for size or planet comparisons, and an arrow when pointing at a detail matters.

## 7. Cadence and length
- Shorts: viral examples run 15–60 s; the leaders' current Shorts run 64–100 s. Keep our 45–55 s (master plan). A 60–75 s test is worth trying once the channel has baseline data.
- Long-form: Kurzgesagt 6–14 min, Veritasium 20–55 min, Anton 13–17 min. Our 8–10 min fits; compilations (20–25 min) match What If's long-session format.
- Recurring formats help viewers come back: "… Explained", "What If …", "… Size Comparison". Rotate them across our three Short slots.
