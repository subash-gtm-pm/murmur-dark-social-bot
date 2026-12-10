# Dark social methodology

The figures a reader should quote are the ones in the README. They are the seed-11 print from `python -m murmur.demo` and the fixture score from `python -m murmur.eval`. This page is the labelling policy and what not to claim. Decisions are in `docs/decisions.md`.

## The claim this system will make

A large share of B2B pipeline is created in places a pixel cannot see: a podcast in someone's headphones, a private Slack, a text from a former coworker. The CRM records the session that showed up later, which is often Direct or Organic. Murmur asks the buyer and stores the answer beside the pixel, then counts the dollars.

## The claim this system will not make

- It does not estimate causal lift. "Lenny's Podcast" on a closed-won deal is not an incrementality result.
- It does not replace last-touch. Both columns stay.
- It does not correct response bias. People who answer are different from people who do not. Economics use responders only, and the funnel reports how many never answered.
- It does not treat the fixture score as production accuracy. The 102 sentences were written for this taxonomy. Seeded buyers reuse those sentences. Generator QA at 1.0 means the pipeline stored the label, not that a new buyer's wording would score the same.

## What "dark social" includes

Included: podcast, private community, peer referral, organic LinkedIn, offline event, newsletter, YouTube, analyst mention, and unspecified word of mouth.

Excluded, even when a buyer typed them: paid search, paid social, outbound, partner, organic search, direct, and review sites. Review sites are buyer-reported and usually link-tracked, so they sit in the `other` family rather than inflating dark social.

## How a sentence becomes a channel

The rules model is a gazetteer plus ordered patterns.

1. A named show, community, newsletter, event, review site, analyst, or creator scores 12.
2. A peer referral that names a company scores 10.
3. An explicit ad, ppc, or sponsored unit scores about 8.
4. Partner language scores 7.6. Outbound language scores 7.4.
5. Peer language without a company scores 6.
6. A generic word ("podcast", "private slack", "linkedin") scores 4.5.
7. Explicit search scores 4.0. Explicit direct ("typed your url", "bookmarked") scores 4.2.
8. Vague memory ("not sure", "word of mouth") scores 2 to 3.2.

The highest score wins. A longer match breaks ties, so "Pavilion dinner" beats "Pavilion", and "Lenny's Newsletter" beats nothing about the podcast because the aliases do not overlap.

Negation looks at the two words in front of a cue. "not a podcast person, I googled you" drops the podcast hit and keeps the search hit. "don't cold email me, I found you in Pavilion Slack" drops outbound and keeps Pavilion.

When a buyer names both an ad and a person at a company, the person wins. The pixel already has the ad. The survey's job is the part the pixel missed. "your SDR emailed me after I heard you on Lenny's podcast" is the podcast, because the named show outranks the outbound cue.

Confidence is `min(0.97, 0.50 + 0.04 * score)`, rounded to two decimals. It is a rank, not a calibrated probability.

## Labelling rules for the fixture set

The gold label is the channel a careful reader would file under the priority above, not a vote about which touch "really" mattered in the buyer's life. Mixed sentences in the fixture file exist so that priority cannot drift quietly:

- `your SDR emailed me after I heard you on Lenny's podcast` is podcast.
- `friend from Stripe said she heard you on a podcast` is peer at Stripe, because "a podcast" is generic and the named employer is specific.
- `saw an ad on LinkedIn and also my VP at Notion won't stop talking about you` is peer at Notion.

`specific_source` is exact. "peer at Stripe" is not "Stripe". "Lenny's Podcast" is not "Lenny".

## Join to revenue

An invitation belongs to a lead. A lead has at most one opportunity in this book. The answer's channel is the self-reported channel of that opportunity. Software last-touch stays the software channel.

Definitions used in the desk and the README:

| Term | Definition |
| --- | --- |
| Response rate | Responded invitations / invitations that have been sent. Scheduled and unsent do not enter the denominator |
| Won ARR | Sum of `amount_arr` where the opportunity is closed won |
| Open pipeline | Sum of `amount_arr` where the opportunity is not closed |
| Influenced ARR | Won ARR + open pipeline. Always shown beside won ARR so pipeline is not briefed as bookings |
| Win rate | Closed-won opportunities / closed opportunities. Open deals are excluded |
| ACV | Average closed-won `amount_arr` |
| Hidden dark social | Software channel is direct or organic search, and the buyer family is dark social |

Cohorts are self-reported. The software economics mart repeats the same opportunities grouped by what the pixel stored, so the two totals can be compared without mixing denominators.

Non-responders are in the funnel and absent from both economics marts. That is deliberate. Inventing a channel for them would launder the gap.

## How the synthetic book was built

Halcyon is not a company. The 220 accounts are combinations of a prefix and a suffix. People use `@example.test`. Software last-touch is drawn from a fixed mix that is heavy on Direct, Organic, paid, and outbound, which is what a B2B CRM usually shows.

Each lead also gets a latent channel from a conditional distribution. Direct and organic leads are usually a podcast, a community, or a peer. Paid leads usually stay paid. The latent channel picks a sentence from the labelled fixture bank. Because the sentence is a labelled fixture, a rules regression fails generator QA as well as the eval gate. It also means the business totals are not an independent test of the classifier. Say that whenever you quote the dollars.

Closed-won flags are assigned to hit the channel's design win rate, instead of flipping a coin on a handful of paid deals and sometimes producing zero wins. The quota is applied to the opportunities that will be answered, which is the population the marts measure. The marts never read the quota or the latent column. They sum `is_won` and `amount_arr` on the classified rows. The README numbers are those sums.

Design win rates, for the record: peer referral 0.48, private community 0.40, podcast 0.30, paid search 0.15, paid social 0.13, outbound 0.22, direct 0.14. Realized responder rates differ because the mix inside "dark social" is not one channel, and because open versus closed is still random. The realized dark-social win rate in seed 11 is 17 / 46 = 37.0%. Paid is 2 / 18 = 11.1%. Outbound is 1 / 5 = 20.0%.

Amounts scale a channel base by segment (SMB 0.72, mid-market 1.20, enterprise 2.05) and a uniform jitter. Peer and community bases are higher than paid search. That is a belief about the book, visible in the generator, and the marts only report the result.

## Response behavior

Immediate response probabilities are higher for peer and community than for direct. Non-responders who are old enough get one reminder. Twenty percent of those are scripted to answer after the reminder, which is why reminders (115) can exceed the gap between sent and responded. Many reminded buyers still never answer. Some recent leads are not old enough to remind.

## What to say in a readout

Safe:

- "In the seed-11 synthetic book, buyers who answered attributed $680,200 of closed-won ARR to dark social, against $49,100 they attributed to paid."
- "Software had called $337,100 of that responder won ARR Direct or Organic. Buyers named a dark-social source on all of it."
- "The rules classifier scores 1.000 accuracy and 1.000 macro-F1 on the 102 labelled sentences, above a 0.95 / 0.90 gate."

Not safe:

- "Dark social produces a 37% win rate at Halcyon." Halcyon is not real, and 37% is this draw of a designed rate.
- "The model is 100% accurate on buyer language." The fixture set is the language it was written against.
- "We should move budget off paid." The system does not identify incrementality, and the paid responder sample is 20 opportunities.
