# Same Owner, Different Name

### A nursing home's record can look quiet while a fine is already on its way. We taught a model to spot the signs in public records.

![The demo: a nursing home with a quiet record, its owner's other homes, how it was ranked on 5 June 2026, and what happened six months later. One ranking was right, one was wrong, then the overall result.](docs/demo.gif)

**▶ [Try the demo](https://ilyas-elm.github.io/tabpfn-rel-nursing-home-fines/).** Pick a real home, meet its owner's other homes, then see what happened next. It takes one minute, and we kept the cases we got wrong.

**▶ [Watch the video](https://ilyas-elm.github.io/tabpfn-rel-nursing-home-fines/video.mp4)** (80 seconds, captions, no sound): the question, the tables, the task and the result.

On 5 June 2026, 7,501 US nursing homes had a quiet record: no fine in three years, no serious problem in the past year. Over the next six months, 382 of them had a new fine made public.

For 203 of those 382, **the inspection behind the fine had already taken place**. The public just could not see the fine yet.

So we asked: could the records that *were* public that day have pointed to these homes?

## The answer in three lines

- **Yes, and better than the official stars.** When each flags one home in ten, our ranking finds 81 of the 382. The stars find 51.
- **The clue we were betting on is real, but not new.** Fines at an owner's other homes do point to risk, but the home's own record already shows it. Knowing the owner finds no extra homes.
- **The best clues were in the home's own file**: its inspections, ratings and staffing, linked together and read as one story.

## Why it matters

Imagine choosing a nursing home for your mother. You look it up on the official website. No recent fines, decent stars. You feel reassured.

What the page cannot tell you is that fines arrive late. Typically, about five months pass between an inspection and the day its fine becomes public. During that time, the fine does not show.

The clues are not secret. They are scattered: inspections in one file, ratings in another, fines in a third, owners in a fourth. And one company can own ten homes under ten different names, with nothing on the front door to tell you.

Each file says a little. We wanted to know what they say together.

## The idea: follow the links

We took 57 editions of the official files, published between January 2022 and December 2026, and connected them. Every home is now linked to its inspections, its ratings, its fines, its owners, and the other homes those owners hold.

![One home in the middle. Thick lines link it to its inspections and to its ratings and staffing. Thin lines link it to its own fines and to its owners, with their other homes. A dotted line links it to its chain.](docs/linked-tables.svg)

Most prediction tools cannot read a web like this. Someone first has to flatten it, by hand, into one giant spreadsheet. **TabPFN-Rel**, the model we used, is built to read linked tables directly.

One detail we want to be open about. The path from a home to its owner, to the owner's other homes, to their fines is too long for the model to follow. So we attached a copy of each fine to the owners the home had on the day the fine became public.

## The result

![Homes later fined found by each ranking, out of 382: picked at random 38, official stars 51, LightGBM on a hand-made table 76, TabPFN-Rel on linked tables 81.](docs/result.svg)

Here is what that means in practice. Take 100 homes with a quiet record:

| How you pick the 100 homes | Homes with a new fine within six months |
|---|---|
| At random | about 5 |
| With the official stars | about 7 |
| With LightGBM, our strongest rival | about 10 |
| **With our ranking** | **about 11** |

That is 30 more homes found than with the stars, and between 18 and 46 more once we allow for luck.

The contest was fair. States fine at very different rates, so a model could look clever just by knowing the map. We removed that advantage: every ranking had to flag one home in ten *inside each state*.

The rival was serious too. **LightGBM** is a widely used prediction tool, and it found 76 homes. That is too close to our 81 to separate, so we call it a tie. The difference is the preparation: LightGBM worked from 108 columns, all prepared by hand. TabPFN-Rel read the linked tables and needed only 19 of those columns.

## The twist

The project is named after a hunch: if an owner's other homes were fined, this one could be next.

**The hunch was right. It just told us almost nothing new.**

On earlier dates, quiet homes whose owner had many other fined homes were 1.7 times as likely to get a new fine as homes whose owner had none. That looks like a strong clue.

But those homes already looked riskier in their own inspections, ratings and staffing. Compare homes with the same risk on their own record, and the gap almost disappears. The owner mostly repeats what the home's own file already says.

A second test agrees. We took the records away one at a time and measured what the ranking lost. Look at the picture again: each line is as thick as that loss. Without the inspections, the ranking suffers. Without the owners, it hardly notices.

That may be the most useful thing we learned: **to know what may come next for a home, read its own file before you look up its owner.** Linked tables made that easy to test. Remove one table, run again, compare.

## Why you can trust these numbers

Predicting the past is easy if you peek. So we ruled out peeking, then checked.

- **We only used what the public could see.** Every fact carries the date of the first official file that showed it. The date printed on a fine is the inspection date, months before anyone outside could know.
- **We tested for leaks.** We hide all the later files, rebuild everything, and require every earlier row to be identical. The check is set to run each time the code changes.
- **We fixed the rules first.** The main comparison and the definition of success were written down before the final test.
- **We took one shot.** The final date was scored once. No second try, no choosing the best run.

## Where it falls short

- **Most flags are false alarms.** Of 745 homes flagged, 81 had a new fine and 664 did not.
- **Most fined homes are missed.** 301 of the 382 were not flagged. Every ranking we tried missed at least three in four.
- **On all homes, LightGBM is better.** Once homes with a recent fine are included, it ranks them more accurately than TabPFN-Rel.
- **This is one test date.** On five earlier dates our ranking also beat the stars in total, but on two of them only just.
- **Owner lists are imperfect.** They may be incomplete, and the official form changed in May 2026, so we used the last list from before the change.
- **A fine is not a measure of care.** It also depends on how each state inspects. "Flagged" means more likely to show a new fine, and nothing more.

That is why this ranking is a reason to ask a question, never a verdict. It is also why the demo names no home and no owner.

## Beyond nursing homes

We only tested nursing homes, but the recipe could suit any public record that arrives late and is spread over several files: restaurant inspections, product recalls, workplace safety reports. Date each fact by the day the public could see it, link the files, write down the rules, then test once.

## Try it yourself

- **In one minute:** open the [demo](https://ilyas-elm.github.io/tabpfn-rel-nursing-home-fines/).
- **On your own computer:** follow the [step-by-step tutorial](docs/tutorial.md). It starts with a quick check of our results, no account needed.
- **For the full method and every number:** read the [technical appendix](docs/appendix.md).

## Credits

- Data: [nursing home archives](https://data.cms.gov/provider-data/archived-data/nursing-homes) of the Centers for Medicare & Medicaid Services (CMS), public domain.
- File reader: [careratings-open-data](https://github.com/watch-digital/careratings-open-data), MIT license.
- Model: TabPFN-Rel, by Prior Labs.

Built for Advent of TabPFN-4, Door 15, the TabPFN-Rel Challenge. The code is under the [MIT license](LICENSE).
