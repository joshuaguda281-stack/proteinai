# ProteinAI Architecture

Status: **proposal for review, revision 2.1** (reconciled with the project notes dated 27/11/26). Nothing under "Phase 1" or later has been implemented. The only built parts are the Vision analysis (image, text, or both), the Farmer Guide, and the redesigned interface.

## Implementation status

**Phase 1 (foundation and AI core) is implemented**, with these deliberate differences from the plan below:

- The 14 Phase 1 tables exist, with one Alembic migration. SQLite runs in WAL mode with foreign keys enforced. Not yet run against PostgreSQL.
- Local sign-in works (Argon2id, rotating refresh tokens, lockout, roles) behind an `AuthProvider` interface. Cognito is not built.
- `refresh_tokens` gained a `family_id` column, and a 10-second grace window stops two tabs from tripping theft detection.
- A non-secret `proteinai_has_session` cookie tells the page whether to try restoring a session.
- Protein names, production profiles and Kenya's counties are seeded as **draft and unreviewed**. Counties were cross-checked against a secondary source only, not the official text.
- The seeded protein list has 54 entries.
- The AI core has the registry, orchestrator, run recorder, trust-labelled claims, dose-withholding policy and number guard. Routing, tools and retrieval are Phase 2.
- Frontend: translation layer (English only), hash routes, sign-in, farm profile and farms, trust labels. Existing screens still contain some inline English text and are not yet fully moved to message files.
- **Consumer portal and marketplace slice (Phase 3, thin version) is also implemented:** listings with lot codes and origin, enquiries
  relayed through the platform, role-based dashboards, and consumer nutrition and recipe capabilities (`consumer.nutrition`, `consumer.recipe`).
  Tables added: `listings`, `enquiries`, `enquiry_messages`, `nutrition_records` (migration 0002). Nutrition is an AI estimate (always labelled,
  confidence capped at Medium, medical claims removed) unless a reviewer enters a sourced value that a second reviewer approves.
- Not built from Phase 2 and 4: land planning, costs and profitability, interpreting written updates and alerts, greenhouse readings, price
  submission and statistics, supply and demand signals, buyers, forecasts, logistics.
- Pending decision (section 16): saved analyses, email verification and password reset are not built.

## 0. What changed in this revision

Revision 1 treated ProteinAI as a website with four modules. Revision 2 makes **the AI the product**. The Farmer Portal, Consumer Portal and Market Intelligence are interfaces through which people reach one shared intelligence system.

New in this revision:

- A **central AI orchestration layer** (section 4) that routes requests to specialised capabilities, calls deterministic tools for arithmetic and rules, retrieves evidence, and checks every answer before it is shown.
- A **capability catalogue** (section 5) covering every capability requested, with its AI workflow, required data and MVP readiness.
- A **six-label trust model** (section 3), including a `computed` label for platform calculations and an `image_observation` label for what the model sees in a photo.
- **Cross-portal data flows** (section 4.8) that share information between farmers, consumers and the market, with privacy thresholds.
- A **feasibility assessment** (section 13) of what works now on the existing AWS setup and what needs data, sensors or integrations.
- A **demonstration plan** for Hack the Fork (section 14) and a revised roadmap (section 15).

**Project notes.** Revision 2.1 reconciles this document with your notes dated 27/11/26, supplied as a typed transcription. Appendix A traces every note item to a capability. The review found three gaps, now closed: storage progress updates (F7), written reports of problems such as "CO2 was too high" (F8), and the explicit items F12 (market and taste outlook for farmers), M7 (market updates) and C7 (product source and origin). The nutrition record also gained a required `basis` field (see 8.3). Four readings of the notes are uncertain and are listed in section 16 and Appendix A.

## 1. Product vision

ProteinAI is an AI system for the African alternative-protein value chain. It does more than identify an insect from a photograph. It helps a person decide what to produce, how to produce it, whether something has gone wrong, what it is worth nutritionally, who wants it, and what it is worth in the market.

| Stage | A question the AI helps answer | Main interface |
|---|---|---|
| **Identify** | What protein is this, and does anything look wrong? | Vision (all users) |
| **Produce** | How should I use my land, what will it cost, how do I grow it? | Farmer Portal |
| **Monitor** | Is my greenhouse or batch on track? What does this alert mean? | Farmer Portal |
| **Nourish** | What is in it nutritionally, and what does that mean for me? | Consumer Portal |
| **Adopt** | How do I cook it, which product suits me, who sells it near me? | Consumer Portal |
| **Trade** | What are prices doing, who needs my product, where should I sell? | Market Intelligence |

The stages feed each other:

```
        Identify -----> Produce -----> Monitor
           ^              |               |
           |              v               v
   scientific       harvest lots     production &
   knowledge  <--- + supply signals   quality data
           |              |               |
           v              v               v
        Nourish <---- Market intelligence <---- Trade
           |              ^
           v              |
         Adopt ---- demand signals, taste feedback
```

Demand and taste feedback flow back to farmers as production recommendations. Farmer production flows into supply estimates. Scientific knowledge supports identification, farming advice and recipes. Section 4.8 defines each flow.

## 2. Architecture decisions

| # | Decision | Detail |
|---|---|---|
| 1 | **AI-centred** | One orchestration layer serves all portals. Portals do not contain their own AI logic. |
| 2 | **Compute with code, explain with AI** | Arithmetic, unit conversion, thresholds, statistics and forecasts are done by tested code. The model explains results and handles language. It does not produce numbers that code can compute. |
| 3 | **Bedrock stays** | The existing Amazon Bedrock Converse integration and model ID (`BEDROCK_MODEL_ID`, default `us.amazon.nova-pro-v1:0`) and region (`us-east-1`) are unchanged. |
| 4 | **Database** | SQLite for the local MVP, written so it can move to PostgreSQL. No RDS, Aurora or DynamoDB is provisioned. |
| 5 | **Authentication** | A simple, secure local login behind an `AuthProvider` interface, so Amazon Cognito can replace it for production. |
| 6 | **Geography** | Kenya first. Countries, regions, currencies, units and sources are data, so other countries are added by adding rows. |
| 7 | **Languages** | English first, Kiswahili planned. All interface text goes through a translation layer from the start. |
| 8 | **Price data** | Farmer-submitted and verified prices only. Each price records source, location, date and unit. No invented prices. No unsupported prediction shown as fact. |
| 9 | **Knowledge sources** | FAO, KALRO, KEBS, KEPHIS, Kenya's Ministry of Agriculture, peer-reviewed publications and recognised international standards, stored with references. |
| 10 | **Marketplace** | Discovery and farmer-consumer enquiries only. No payments, commissions or order management yet. |
| 11 | **Cost** | No new AWS resources and no recurring infrastructure cost. Amazon Bedrock per-request usage is the only AWS spend, and it is capped by per-user quotas. |
| 12 | **No synthetic data as real data** | Demonstration data, if used at all, is separate, watermarked, and needs your approval (section 14). |

## 3. Trust model

Every statement of substance shown to a user carries one of six labels. The labels are set by the **server**, not by the model.

| Label | Meaning | Example | Shown to the user as |
|---|---|---|---|
| `verified` | From an approved source passage that a reviewer has approved, with a citation. | "Protein content of X is Y g per 100 g (Source, table, year)" | Cited statement with a source link |
| `image_observation` | What the AI reports seeing in an uploaded photo. It is a reading of that one photo, not a fact about the batch. | "Darker patches on several larvae" | "Seen in the photo (AI reading)" |
| `user_submitted` | Entered or described by a farmer, consumer or other user. Prices also carry a separate verification status. | "Day 7: 60% germinated" | "Reported by you" or "Reported by a user" |
| `computed` | Calculated by platform code from stated inputs. Reliable only as far as its inputs. | "Break-even price: KES 310 per kg" | The result with its inputs and formula |
| `ai_generated` | Text or a suggestion written by the model. It may be wrong. | A recipe, a recommendation, an estimate | "AI suggestion", with sources listed or "no sources found" |
| `demo` | Synthetic data for demonstration only. | A sample price series | Watermarked, only in a demo workspace |

### Rules the system enforces

1. **The model cannot create a `verified` claim.** A claim can be `verified` only if it cites a passage ID that was actually retrieved in this run and that a reviewer has approved. The server checks the ID. The passage text is shown next to the claim so the reader can see the source. Residual risk: a model can still paraphrase a passage badly. This is reduced by showing the quote, by evaluation tests, and by a feedback button on every claim.
2. **Number guard.** Any number a claim states about a price, a nutrient, a dose or a temperature range must appear in the supplied context, a tool result or a retrieved passage. A number that does not is removed, or the claim is downgraded to `ai_generated` with a visible flag. For doses and prices the claim is dropped.
3. **Regulated content.** Pesticide and fertiliser doses, legal or regulatory statements, and health claims are only shown when `verified` and scoped to the user's country. Otherwise the AI says it cannot give that and points to the relevant authority or extension officer.
4. **Forecasts.** A forecast is only produced when enough verified observations exist (the minimum is configurable). It is shown with its interval, the number of observations, the date range and the method, and is always labelled `ai_generated` or `computed` (never as fact). Below the threshold the answer is "not enough data".
5. **No blending.** A single sentence never mixes labels. A recommendation based on a verified passage and a user's reported observation is shown as two linked claims.
6. **Visual observations are not diagnoses.** The existing safeguards stay: concern level is separate from diagnostic certainty, a normal-looking sample is never called safe, and laboratory confirmation is recommended where relevant.

### Knowledge sources

Priority order for the knowledge base:

1. FAO publications and datasets, and Codex Alimentarius and other recognised international food and agricultural standards.
2. Kenyan institutions: KALRO (research), KEBS (standards), KEPHIS (plant health and seed regulation), and Kenya's Ministry of Agriculture.
3. Relevant peer-reviewed scientific publications.

Each `Source` records the publisher, title, URL or document ID, publication date, retrieval date, **licence or reuse terms**, and a trust tier. Before any document is ingested, its reuse terms are checked. Where text cannot be copied, only a link and a short reviewer-written summary are stored. No documents or URLs are invented. The initial list comes from you or a subject-matter reviewer.

## 4. AI architecture

### 4.1 Principles

1. **One brain, many interfaces.** Portals call the AI gateway. They do not call Bedrock.
2. **Compute with code, explain with AI.** Tools do the maths. The model explains.
3. **Retrieve, then generate** for factual domains (nutrition, regulation, agronomy, disease).
4. **Data through services, with permissions.** The AI sees only what the current user may see, assembled by domain services. It never has raw database access.
5. **Fail honestly.** Missing data produces "not enough data" or "no sources found", never a guess presented as fact.
6. **Everything is recorded.** Each AI run is logged (capability, prompt version, model, tokens, sources, validation result) for cost control, evaluation and audit.

### 4.2 Components

```
Portals (React)  ->  POST /api/v1/ai/...
                           |
                     AI Gateway
              auth, quotas, rate limits, language
                           |
                     Orchestrator
   +--------+---------+---------+----------+-----------+
   | Router | Context | Tool    | Retriever| Prompt    |
   | (intent| assembler| runner | (knowledge| builder  |
   |  ->    | (domain  | (code)  |  search)  | (versioned)|
   |capability)|services)|        |           |           |
   +--------+---------+---------+----------+-----------+
                           |
                    LLM gateway  ->  Amazon Bedrock (existing)
                           |
                   Output validator
      schema check, provenance labels, number guard, safety policy
                           |
                     Run recorder (ai_runs)
                           |
              Domain services  <->  SQLite (PostgreSQL later)
              Knowledge store  <->  SQLite FTS5 search
```

### 4.3 Request lifecycle

1. **Gateway:** authenticate (or treat as anonymous), apply rate limits and the user's quota, detect language.
2. **Route:** pick a capability. A form submission names its capability directly. A free-text question to the assistant is routed by rules first (keywords and entities), then by a small classification call if rules are unsure.
3. **Permissions:** check the user may use the capability and the records it needs.
4. **Assemble context:** domain services return only the records the user may access (their farm, their cycle, public prices, public nutrition records).
5. **Run tools:** deterministic calculations on that context (for example allocate acres, total costs, compare readings with thresholds).
6. **Retrieve evidence:** search the knowledge store, filtered by country, topic and trust tier. Retrieved text is passed as delimited data, never as instructions.
7. **Build prompt:** a versioned template with the context, tool results, passages and the output schema. The existing Vision prompt and its safeguards are reused unchanged for image and text analysis.
8. **Call the model** through the LLM gateway.
9. **Validate:** parse against the schema, assign provenance labels, run the number guard and the safety policy, cap confidence where the evidence is weak (for example text-only analysis).
10. **Record** the run, and **return** a structured response made of labelled claims.
11. **Write actions need confirmation.** The AI may propose creating a cycle or a log entry. Nothing is saved until the user confirms.

### 4.4 Capability registry

A **capability** is a registered unit of intelligence. Adding one means adding a module and registering it, with no change to the portals.

```python
Capability(
    id="farmer.interpret_update",
    inputs=UpdateInput,                 # request schema
    permissions=["farmer"],
    context=["cycle", "profile", "recent_logs"],
    tools=["stage_calculator"],
    retrieval=Scope(topics=["germination"], country="from_farm"),
    prompt="interpret_update@1",        # versioned template
    output=UpdateInterpretation,        # response schema
    policy=["no_diagnosis", "regulated_content_needs_source"],
    quota_class="standard",
)
```

The existing features become capabilities with **no behaviour change**: `protein.identify` (image, text, or both) and `guide.answer` (Farmer Guide).

### 4.5 Routing and assistant

- **Direct capability endpoints** are the default for forms: predictable, testable and cheaper.
- **`POST /ai/ask`** is a free-text assistant. It decides which capability fits ("My CO2 alert is going off" leads to alert interpretation), asks for missing inputs, and calls the capability. The router never answers factual questions itself.
- **Workflows** are fixed sequences of capabilities, for example *plan farm, then cost it, then check market evidence*. There are no autonomous agent loops in the MVP.

### 4.6 Deterministic tools

Implemented in plain Python and covered by unit tests. The model never replaces them.

| Tool | Does |
|---|---|
| `unit_converter` | Acres, hectares, kg, bags, litres, currencies in minor units |
| `area_allocator` | Divides a total area among enterprises under constraints (minimum plot sizes, rotation, buffers, budget). Totals always equal the input area. |
| `cost_calculator` | Totals and per-unit costs from cost lines |
| `profitability` | Revenue, margin, break-even price and yield, sensitivity to price and yield changes |
| `price_stats` | Median, range, spread and trend of verified prices, with count and date range |
| `forecast_gate` and `simple_forecast` | Checks the data threshold, then a transparent method (for example seasonal-naive or moving average) with an interval. The model explains it. It does not produce it. |
| `threshold_checker` | Compares sensor or manual readings with profile or user-set ranges |
| `stage_calculator` | Day count since sowing or start, and expected stage windows from the profile where a reviewer has entered them |
| `logistics_cost_estimator` | Cost and spoilage exposure of user-supplied transport options |
| `nutrition_aggregator` | Nutrients per serving or per recipe from verified nutrition records, and price per 10 g protein |
| `recipe_scaler` | Scales quantities |

### 4.7 Retrieval

- Knowledge passages are stored in SQLite and searched with **SQLite FTS5** full-text search. FTS5 and the JSON functions work in this environment (SQLite 3.40), so this needs no new service and no cost.
- Filters: country, topic, source type, trust tier, language.
- Vector embeddings are optional later. They would use a Bedrock embedding model (per-call cost, and I have not verified that the current role can invoke one). They are not needed for the MVP.
- With an empty or thin corpus, the system says "no supporting sources found" and lowers confidence. It does not fall back to model memory presented as evidence.

### 4.8 Cross-portal sharing

Sharing happens through domain services and **derived signals**, not by giving one portal's raw data to another. No message queue or event service is needed. Aggregation runs on demand or from a scheduled command, in-process.

| From | To | What flows | Privacy rule |
|---|---|---|---|
| Farmer production (cycles, expected harvests) | Market intelligence | `supply_signals` by product, region and month | Shown only when at least N farms contribute (N configurable, starting at 5). No farm is identifiable. |
| Market demand (enquiries, searches, verified prices) | Farmer recommendations | `demand_signals` and price summaries in the context for production and planting advice | Aggregated by product and region with minimum counts |
| Nutrition records | Consumer recommendations and comparison | Per-serving nutrients, price per 10 g protein | Verified records only. Estimates are labelled. |
| Consumer taste feedback | Product insights, farmers, market intelligence | `product_insights`: ratings, themes, repeat interest | Minimum number of responses. No individual shown. |
| Scientific knowledge | Identification, farming advice, recipes, consumer explanations | Retrieved passages with citations | Country scoped |
| Saved Vision analyses (opt-in) | Cycle history and farm recommendations | Repeated abnormalities, timing | Owner only |
| Harvest and storage lots | Listings and consumer origin | Lot code, farmer identity (as the farmer permits), region | Contact details hidden by default |

### 4.9 Cost control

- Per-capability token limits and per-user daily quotas (higher for signed-in users).
- Tools and retrieval are free of model cost, so they run first and reduce what the model must do.
- Results of identical retrieval and tool calls are cached for a short time.
- Every run records tokens and model, so usage can be monitored. Bedrock is billed per request, so there is no standing cost.

### 4.10 Evaluation

- **Contract tests** with mocked Bedrock, run on every change (already in place for Vision).
- **Golden question sets** per capability, run against real Bedrock on demand. They check schema validity, provenance correctness, number-guard hits, and correct refusals (for example "give me a pesticide dose" with no verified source must be declined).
- **Image validation** needs an expert-labelled set of normal and abnormal photos. Until it exists, no accuracy figure is claimed, and the interface does not present screening as validated disease detection.
- **Human review queue** for knowledge passages, profiles, prices and farmer verification.

### 4.11 Prompts, models and language

- Prompts live in the repository, are versioned, and every run records the version.
- `BEDROCK_MODEL_ID` and the region are unchanged. The design allows a per-capability model setting later without a code change. No model is changed now.
- For Kiswahili, the capability prompt includes a language instruction. Safety wording (limitations, laboratory referral, allergen notes) uses **human-reviewed** translations, not machine output.

## 5. Capability catalogue

### Readiness tiers

| Tier | Meaning |
|---|---|
| **A** | Works with the **existing** AWS Bedrock access, SQLite and user-entered input. No new data, sensors or integrations. |
| **B** | Works once we **load a small curated dataset**: reviewed source documents, reference values, profile ranges, or a directory. Someone has to supply and review it. |
| **C** | Needs **external datasets, integrations, hardware, or enough accumulated real user data** that does not exist yet. |

Where a capability spans tiers, the entry says which part is which. "Built" means it already works today.

### 5.1 Protein intelligence

| ID | Capability | AI workflow | Data required | Tier |
|---|---|---|---|---|
| P1 | **Identify from an image, a description, or both**, including custom proteins | Prepare the image, build the mode-specific prompt, call Bedrock, normalise, label what was seen versus reported | None | **A, built** |
| P2 | **Screen for abnormalities, disease indicators, spoilage and quality concerns** | Same call. Output separates visible evidence, concern level, possible explanations and confidence. | None to run. Accuracy validation needs an expert-labelled image set. | **A, built.** Validation: **C** |
| P3 | **Composition, nutritional value, scientific names, production information** | Look up verified nutrition records. If none exist, the model gives a labelled estimate with a range and says it is not a measured value. | Verified food-composition values for the proteins covered | Estimates: **A**. Verified values: **B** |
| P4 | **Evidence from credible sources** | Retrieve passages (FTS5), answer from them with citations, show the quote. No passage means no `verified` claims. | A curated corpus of FAO, KALRO, KEBS, KEPHIS, ministry and peer-reviewed material | **B** |
| P5 | **Separate confirmed knowledge, visual observations, user reports and AI suggestions** | Server assigns the six trust labels to each claim. Seen versus reported separation already exists in the Vision output. | None | Seen versus reported: **A, built**. Full labels: **A**, Phase 1 |
| P6 | **Custom protein types** | Free text always accepted and passed through. A user may propose a new catalogue entry, which a reviewer approves. | None to use. Reviewer for catalogue entries. | Use: **A, built**. Catalogue: **B** |
| P7 | **Link screening to a production cycle** | Save a result (without the image) to a cycle, and surface repeated abnormalities in later advice | Needs cycles (Phase 2) | **A** after Phase 2 |

### 5.2 Farmer intelligence

| ID | Capability | AI workflow | Data required | Tier |
|---|---|---|---|---|
| F1 | **Farm planning and land subdivision** (for example 20 acres) | User gives area, region, water, labour, capital and goals. `area_allocator` produces candidate splits that sum to the total. `cost_calculator` and `profitability` run on each. The model explains trade-offs and what to check. | User inputs. For agronomic suitability: reviewed production-profile requirements. For soil and climate suitability: soil and climate datasets. | Allocation, costing, explanation: **A**. Grounded suitability: **B**. Soil and climate fit: **C** |
| F2 | **Seed, substrate and raw-material sourcing** | From the production profile's input list and the farm's region, list what to source, quality checks and questions for suppliers. Show suppliers only from the directory. | Profile inputs. Seed regulation material (for example KEPHIS). A supplier directory. | What to source and what to check: **A**. Cited regulation: **B**. Supplier names: **C** (community-built and reviewed). The AI never invents suppliers. |
| F3 | **Production costs and profitability** | `cost_calculator` and `profitability`. The model explains sensitivity and where costs can fall. With no price, it shows costs and the **break-even price**, not a predicted profit. | User-entered costs and prices, or verified prices | **A** |
| F4 | **Cultivation techniques and recommendations** | Retrieve profile and passages, produce stage-by-stage guidance with citations where available | Reviewed profiles and corpus | General guidance (labelled AI): **A**. Cited guidance: **B** |
| F5 | **Soil, rainfall, pesticide and fertiliser guidance** | User supplies soil test and rainfall (or later fetched). The model explains. Doses and product recommendations are blocked unless verified for the country. | Soil test values, rainfall data, fertiliser recommendations, the register of approved pesticide products | Explaining user-supplied values and general principles: **A**. Cited recommendations and approved-product guidance: **B**. Automatic soil and rainfall data: **C** |
| F6 | **Greenhouse monitoring** (temperature, humidity, CO2) | Readings entered by hand or uploaded as CSV. `threshold_checker` compares with ranges. Charts and trends. | Ranges per production profile (reviewed) or user-set | Manual and CSV: **A**. Live sensors: **C** |
| F7 | **Interpret written progress updates, including storage updates** (for example "Day 7: 60% germinated", "Day 12 in storage: some grain smells musty") | The model extracts a structured event (day, stage, measurement, issue, uncertainty). `stage_calculator` compares the day count with expected windows if a reviewer has entered them. The model comments, flags what is unclear and asks for missing facts. A storage update that mentions spoilage signs is flagged, and the app suggests a photo for screening (P2). | The update. Expected timelines from a reviewed profile. | Extraction and generic commentary: **A**. Comparison with expected timelines: **B** |
| F8 | **Interpret alerts and written reports of problems** (for example a CO2 alert, or a text update saying "CO2 was too high") | A rule fires on a reading, or the farmer reports the problem in writing. A written report is recorded as `user_submitted` and no reading is invented. The AI asks for the value, the time and the ventilation state. Context is the recent readings, stage and ventilation notes. The model suggests likely causes and checks, and a worker-safety reminder for enclosed spaces. | A threshold (user-set, or reviewed profile value), recent readings | With user-set thresholds and manual readings: **A**. Reviewed thresholds: **B**. Live feed: **C** |
| F9 | **Track growth, harvest, storage and production** | Log entries, stages and lots. The model summarises progress and flags gaps. | None (user entry) | **A**, Phase 2 |
| F10 | **Transportation and distribution recommendations** | `logistics_cost_estimator` on user-entered options (distance, rate, time) with spoilage exposure from the profile's storage rules. The model compares options. | User-entered transport options. For road and rate data: external data. | **A** with user-entered figures. Map and rate data: **C** (map services have per-use charges, so I would avoid them for now) |
| F11 | **Predict market prices and demand** | `forecast_gate`, then a simple transparent method with an interval, explained by the model. Below the threshold the answer is "not enough data". | A series of verified prices over time | Mechanism: **A**. Useful output needs real history: **C** |
| F12 | **Market and taste outlook for farmers** | Shows the farmer verified price summaries, demand signals and aggregated consumer taste feedback for their product and region, with counts and dates. "Taste" here is reported consumer feedback, not a prediction. The price outlook follows the F11 data gate. The model explains and suggests adjustments, for example if consumers report a product is too dry. | Prices, demand signals, taste feedback with enough responses | Mechanism **A**. Content **C** |

### 5.3 Consumer intelligence

| ID | Capability | AI workflow | Data required | Tier |
|---|---|---|---|---|
| C1 | **Recipes and preparation guidance** | Product, nutrition, dietary preferences, allergens and language go in. The model returns a recipe in a schema. Post-checks add cooking and storage safety notes and allergen warnings. Labelled `ai_generated`. | Allergen and food-safety statements from sources (for example, edible insects can cause reactions in some people, including some with shellfish allergy, which needs a cited source before launch) | Recipes: **A**. Cited safety notes: **B** |
| C2 | **Nutrition: protein, calories, amino acids, other nutrients** | `nutrition_aggregator` over verified records. Estimates are labelled and shown as ranges. | Food-composition data for each product (with licence checked) | Estimates: **A**. Verified: **B** |
| C3 | **Explain nutritional benefits of different proteins** | Retrieve passages and nutrition records, explain with citations. No medical or disease claims. | Corpus and nutrition records | **A** (labelled) and **B** (cited) |
| C4 | **Product discovery and comparison** | Catalogue search. Comparison table with `computed` values such as protein per 100 g and price per 10 g protein. The model explains differences. | Catalogue (seeded from the protein list), nutrition records, listings and prices | Catalogue and comparison: **A**/**B**. Real listings and prices: **C** (needs farmers) |
| C5 | **Connect consumers directly with farmers** | Enquiries relayed through the platform. The AI can help draft an enquiry, and never shares contact details. | Real farmers with listings | Mechanism: **A**. Content: **C** |
| C6 | **Consumer feedback on taste and preference** | Ratings, tags and free text are stored. The model summarises themes once a minimum number of responses exist. Labelled `ai_generated`. | Real consumer responses | Collection: **A**. Insight: **C** |
| C7 | **Product source and origin** ("source: from farmer") | Every product page shows the farmer (as the farmer permits), region, lot code, harvest and storage dates, and any screening summary the farmer chose to share | Lots from Phase 2, listings | Mechanism **A**. Content **C** |

### 5.4 Market intelligence

| ID | Capability | AI workflow | Data required | Tier |
|---|---|---|---|---|
| M1 | **Analyse farmer-submitted and verified prices** | `price_stats` with count, dates, location and verification status. The model explains. Verified prices are the default view. | Submitted prices | Mechanism: **A**. Value depends on volume: **C** |
| M2 | **Track production costs, supply, demand and trends** | Costs from cycles, supply and demand from signals (section 4.8), trends from `price_stats` | Cycles, enquiries, prices | Mechanism: **A**. Data volume: **C** |
| M3 | **Forecast prices and demand** | See F11. Never produced below the data threshold. | Verified price history | **C** |
| M4 | **Identify potential buyers and opportunities** | Match harvest lots to registered buyer profiles by product, region and quantity. The model explains the match. Buyers are never invented. | Buyer profiles (businesses register themselves) | Mechanism: **A**. Buyers: **C** |
| M5 | **Market and product recommendations** | Combine demand signals, verified prices, cost and profile to suggest what to produce or sell, with the evidence shown | Demand, price and cost data | **C** |
| M6 | **Data integrity** | The trust-model rules (section 3) apply to every market output | None | **A** |
| M7 | **Market updates** | A periodic summary for farmers and buyers: price changes, new demand, and new listings in their region, built from verified data with counts and dates. It reports what happened. It is not a prediction. | Prices, signals, listings | Mechanism **A**. Content **C** |

### 5.5 Shared knowledge system

| ID | Capability | Workflow | Tier |
|---|---|---|---|
| S1 | **Shared knowledge store** (sources, passages, nutrition, production profiles) | One store, reviewed, used by every capability | **B** |
| S2 | **Cross-portal signals** | Aggregation jobs in section 4.8 | Mechanism **A**, data **C** |
| S3 | **Provenance and citations** | Section 3 | **A** |
| S4 | **Assistant** that routes a question to the right capability | Section 4.5 | **A** |
| S5 | **Run log, quotas and evaluation** | Sections 4.9 and 4.10 | **A** |

## 6. System overview

```
Browser (React 19 + Vite)
   areas: /analyse  /guide  /farmer  /shop  /market  /assistant     i18n: en (sw planned)
        |
        v   JSON over HTTPS  (/api/v1/...)
FastAPI application
   api/            routers, request and response schemas, dependencies
   ai/             gateway, orchestrator, router, registry, context, retrieval,
                   validators, tools, capabilities, prompts
   domains/        identity | geography | catalogue | production | marketplace
                   market_intel | knowledge | protein_intel (data side)
   core/           config, security, db session, errors, rate limiting, logging
   integrations/   bedrock (LLM gateway), auth providers (local, cognito later)
        |
        +--> SQLite file (local)  ->  PostgreSQL (later)
        +--> Amazon Bedrock Runtime (existing, pay per call)
```

### Proposed backend layout

The current `backend/main.py` (740 lines) is split by moving code, not rewriting it.

```
backend/
  main.py                    # app factory, middleware, router mounting, static frontend
  core/                      # config, db, security, errors, ratelimit
  integrations/
    bedrock.py               # call_bedrock and error mapping (moved from main.py)
    auth/                    # base.py (AuthProvider), local.py, cognito.py (later)
  ai/
    gateway.py  orchestrator.py  router.py  registry.py  context.py  retrieval.py
    validators/              # schema.py  provenance.py  numbers.py  safety.py
    tools/                   # units.py  area_allocator.py  costing.py  price_stats.py
                             # thresholds.py  stages.py  logistics.py  nutrition.py  forecast.py
    capabilities/            # protein_identify.py (moved Vision code)  guide_answer.py
                             # farmer_plan.py  farmer_update.py  farmer_alert.py  ...
    prompts/                 # versioned templates; VISION_SYSTEM moves here unchanged
  domains/
    identity/ geography/ catalogue/ production/ marketplace/ market_intel/ knowledge/
  api/v1/                    # one router per domain, plus ai.py
  migrations/                # Alembic
  tests/
```

Each domain package holds `models.py`, `schemas.py`, `service.py` and `repository.py`. Routers call services. Services call repositories. A domain never imports another domain's repository, only its service. The AI layer reads data **only through domain services**, so permissions are applied in one place.

### Frontend structure

The React app keeps its current components and adds route areas for each portal. One API client, the translation layer, and a shared **AI response renderer** are used everywhere. The renderer shows each claim with its trust label, a "show source" control for cited claims, and the standard limitations. New capabilities add a form and register a schema, not a new rendering system.

## 7. SQLite now, PostgreSQL later

To make the move cheap, the code follows these rules from day one:

1. **SQLAlchemy 2.x with Alembic migrations.** No raw SQL strings with SQLite-only syntax. Migrations use Alembic's batch mode, which SQLite needs.
2. **Portable types only.** `String` or native `Uuid` for IDs (UUIDs, not auto-increment integers, so IDs never collide when data moves). Generic `JSON` for flexible fields. `DateTime(timezone=True)`, always stored in UTC. No SQLite `rowid` tricks.
3. **Money as integers.** Prices are stored as integer minor units plus an ISO currency code (for example KES). No floating-point money.
4. **Constraints in the schema.** Foreign keys (SQLite needs `PRAGMA foreign_keys=ON` on every connection), `CHECK` constraints, and unique indexes. Not left to application code only.
5. **One session per request.** No global sessions. Transactions are explicit.
6. **SQLite settings for safety:** WAL mode and a busy timeout. SQLite is fine for one server process. It is not the plan for several concurrent servers, which is when PostgreSQL takes over.
7. **Migration test.** Before production, run the migrations and the test suite against PostgreSQL (a local container is enough) to prove portability.

The SQLite database file lives outside the web root, is in `.gitignore`, and is backed up by copying the file while the app is stopped, or with SQLite's backup command.

## 8. Proposed database schema

Conventions: every table has `id` (UUID), `created_at`, `updated_at`. Tables marked **P1** are created in Phase 1. Others are designed now so the shape is agreed, and are built in later phases. "FK" means foreign key.

### 8.1 Identity (P1)

**`users`**
| Column | Notes |
|---|---|
| `id` | UUID |
| `auth_provider` | `local` now, `cognito` later |
| `auth_subject` | The provider's user ID. For local this is the user's own ID. This is the field Cognito will fill. |
| `email` | Unique, lower-cased. Nullable later to allow phone-only sign-up. |
| `phone` | Optional, for later SMS use |
| `password_hash` | Argon2id. Null for Cognito users. |
| `display_name` | |
| `role` | `farmer`, `consumer`, `reviewer`, `admin` |
| `preferred_language` | `en`, `sw` |
| `country_code` | FK to `countries` |
| `is_active`, `email_verified_at`, `last_login_at` | |
| `failed_login_count`, `locked_until` | Lockout state |

**`refresh_tokens`**: `user_id` FK, `token_hash` (never the raw token), `expires_at`, `revoked_at`, `replaced_by`, `user_agent`.

**`audit_log`**: `actor_user_id`, `action`, `entity_type`, `entity_id`, `detail` (JSON, no secrets), `ip_hash`, `created_at`. Append-only.

**`farmer_profiles`** (P1): `user_id` FK (unique), `farm_name`, `bio`, `public_contact_ok` (bool, default false), `verified_status` (`unverified`, `pending`, `verified`), `verified_by`, `verified_at`.

**`farms`** (P1): `farmer_profile_id` FK, `name`, `region_id` FK, `latitude`, `longitude` (optional, coarse by default), `area_value`, `area_unit` (`acre`, `hectare`, `m2`), `water_source`, `power_source`, `connectivity`, `notes`.

**`consumer_profiles`** (later): `user_id` FK, `dietary_preferences` (JSON), `region_id` FK.

### 8.2 Geography and reference data (P1)

**`countries`**: `code` (ISO 3166-1 alpha-2), `name`, `default_currency`, `default_language`, `is_enabled`. Kenya enabled; others added as rows.

**`regions`**: `country_code` FK, `parent_id` FK (self), `level` (1 = county or equivalent, 2 = sub-county, and so on), `name`, `code`. One table handles any country's administrative hierarchy. Kenya's counties are seeded from an official list, checked before loading.

**`currencies`**: `code` (ISO 4217), `minor_unit_digits`.

**`units`**: `code`, `dimension` (`mass`, `volume`, `area`, `count`), `to_base_factor`, `base_unit`. Used for prices, areas and quantities, so "per kg" and "per 90 kg bag" are comparable.

**`markets`** (P1 table, used from Phase 4): `country_code`, `region_id`, `name`, `market_type`.

### 8.3 Catalogue (P1 for proteins, products later)

**`protein_sources`**: `slug`, `category` (`insect`, `legume`, `plant_protein`, `fungi`, `algae`, `emerging`, `other`), `common_name`, `scientific_name`, `description`, `is_user_defined` (true for custom entries not in the seed list), `provenance`, `status` (`draft`, `approved`).

**`protein_source_names`**: `protein_source_id` FK, `language`, `name`, `region_id` (local names, for example Swahili and community names).

**`products`** (later): `protein_source_id` FK, `form` (`fresh`, `dried`, `powder`, `paste`, `processed`), `name`, `description`, `provenance`.

**`nutrition_records`** (later): `product_id` FK, `per_quantity` (default 100 g), `basis` (`fresh_weight`, `dry_matter`, `as_sold`; **required**, because a protein percentage differs greatly between fresh and dry weight), `protein_g`, `energy_kcal`, `fat_g`, `carbohydrate_g`, `fibre_g`, `micronutrients` (JSON), `life_stage_or_processing`, `source_id` FK (**required**), `method_note`, `provenance`. A nutrition value with no source cannot be saved as `verified`.

**`recipes`** (later): `product_id` FK, `title`, `steps` (JSON), `time_minutes`, `servings`, `language`, `provenance`, `food_safety_note`.

### 8.4 Production (profiles in P1, cycles later)

**`production_profiles`** (P1)

A profile describes how a kind of protein is produced. It is data, so adding a new production system does not need new code.

| Column | Notes |
|---|---|
| `slug`, `name`, `category` | for example `insect-larvae-indoor`, `legume-field`, `fungi-substrate`, `algae-pond` |
| `version`, `status` | `draft`, `reviewed`, `approved` |
| `definition` | JSON, validated by a schema: stages, parameters (unit, target range, source), inputs, cost templates, monitored metrics, known risks, harvest and storage rules |
| `source_ids` | The sources each parameter comes from |
| `provenance` | A starter profile is `ai_generated` or `draft` until a reviewer approves it |

Example `definition` shape:

```json
{
  "stages": [{"key": "larva", "name": "Larval growth", "typical_days": null}],
  "parameters": [{"key": "temperature_c", "unit": "C", "min": null, "max": null, "source_id": null}],
  "inputs": [{"key": "substrate", "unit": "kg"}],
  "cost_templates": [{"key": "labour"}, {"key": "energy"}],
  "metrics": ["temperature_c", "humidity_pct"],
  "risks": [],
  "harvest": {}, "storage": {}
}
```

Values are left empty until a reviewer fills them from sources. The starter profiles ship with **no target numbers**, so nothing unverified appears as guidance.

**`production_cycles`** (later): `farm_id` FK, `protein_source_id` FK, `profile_id` + `profile_version`, `name`, `started_on`, `status`, `area_value` + `area_unit` or `unit_count`, `parameter_values` (JSON, validated against the profile), `notes`.

**`cycle_stages`** (later): `cycle_id`, `stage_key`, `started_on`, `ended_on`, `notes`.

**`log_entries`** (later): `cycle_id`, `entry_type` (`text_update`, `measurement`, `germination`, `harvest`, `storage`, `issue`), `body`, `measurements` (JSON), `occurred_at`, `analysis_id` (optional link to a Vision result), `provenance` (`user_submitted`).

**`cost_lines`** (later): `cycle_id`, `category`, `description`, `amount_minor`, `currency`, `quantity`, `unit`, `incurred_on`.

**`harvests`**, **`storage_lots`** (later): quantities with units, dates, conditions, and a unique **lot code** that links a cycle to a marketplace listing (this is how origin is traced).

**`input_suppliers`**, **`logistics_plans`** (later).

### 8.5 Monitoring (later)

**`devices`**, **`sensor_readings`** (`device_id`, `metric`, `value`, `unit`, `recorded_at`, `source` = `manual` or `device`), **`alert_rules`**, **`alerts`**. Manual entry comes first. Device ingestion comes last.

### 8.6 Marketplace (later, enquiries only)

**`listings`**: `storage_lot_id` FK, `farmer_profile_id` FK, `product_id` FK, `title`, `description`, `quantity_available` + `unit`, `asking_price_minor` + `currency` + `price_unit`, `region_id`, `status`, `provenance`. A listing is an advert, not a sale.

**`enquiries`**: `listing_id` FK, `consumer_user_id` FK, `message`, `status`. **`enquiry_messages`**: `enquiry_id`, `sender_user_id`, `body`. Messages are relayed through the platform. Contact details stay hidden unless the farmer chooses to share them.

**`reports`**: users can report a listing or message. **`reviews`** are deferred.

Not in scope: orders, payments, commissions, delivery.

### 8.7 Market data (price table in P1 design, features later)

**`price_observations`**

| Column | Notes |
|---|---|
| `protein_source_id` / `product_id` | What was priced |
| `market_id` / `region_id` | Where. At least one is required. |
| `price_amount_minor`, `currency` | Integer minor units and ISO code |
| `unit` + `unit_quantity` | for example `kg` and 1, or `bag` and 90 |
| `observed_on` | Date the price was seen. Not the submission date. |
| `source_type` | `farmer_submitted`, `market_survey`, `trader_report`, `official_statistics` |
| `source_id` | FK to `sources` when the price comes from a document |
| `submitted_by` | User |
| `verification_status` | `unverified`, `verified`, `rejected`, `flagged` |
| `verified_by`, `verified_at`, `verification_note` | |
| `provenance` | `user_submitted` or `verified` |

Rules: all of source, location, date and unit are required to save a price. Out-of-range prices are **flagged for review, not deleted**. Summaries show verified prices by default, and unverified prices only when clearly labelled. **No AI-generated prices are stored in this table.**

**`demand_signals`** (later): enquiries and searches, aggregated by product and region, with privacy thresholds so small groups cannot be identified.

**`forecasts`** (later): `method`, `inputs_description`, `period`, `point_estimate`, `interval_low`, `interval_high`, `data_points_used`, `generated_at`, `provenance` = `ai_generated`. A forecast is only created when there is enough verified history (the minimum is set in configuration). The interface says "estimate based on N observations" and shows the interval.

### 8.8 Knowledge (P1 for sources, passages with retrieval later)

**`sources`**: `publisher`, `publisher_type` (`fao`, `kalro`, `kebs`, `kephis`, `ministry`, `peer_reviewed`, `standard`, `other`), `title`, `authors`, `identifier` (DOI, standard number or URL), `published_on`, `retrieved_on`, `licence_note`, `trust_tier`, `language`, `status`.

**`knowledge_passages`** (later): `source_id` FK, `locator` (page or section), `text` or `summary`, `topic_tags`, `region_scope`, `reviewed_by`, `reviewed_at`, `status`.

**`citations`** (later): links an AI answer (or a record) to the passages it used.

### 8.9 Protein intelligence

**`analyses`** (later, behind a user choice): `user_id`, `cycle_id` (optional), `input_mode`, `result` (JSON, the normalised analysis), `model_id`, `prompt_version`, `created_at`. **Images are not stored.** The current behaviour (nothing persisted) stays the default. Saving a result to a farm's history is an explicit user action. Storing images would be a separate, later decision with retention rules.

### 8.10 AI orchestration tables

**`ai_runs`** (P1): `capability_id`, `user_id` (nullable for anonymous), `prompt_version`, `model_id`, `input_mode`, `input_tokens`, `output_tokens`, `latency_ms`, `retrieved_passage_ids` (JSON), `tools_used` (JSON), `validation_result` (JSON: schema ok, number-guard flags, policy flags), `status` (`ok`, `refused`, `error`), `language`, `created_at`. **No prompt or response text and no uploaded images are stored by default.** It exists for cost monitoring, evaluation and audit.

**`ai_feedback`** (later): `ai_run_id`, `user_id`, `claim_ref`, `rating` or `flag` (`wrong`, `unsafe`, `unhelpful`, `helpful`), `note`. Feeds the review queue.

**`user_quotas`** (later): `user_id`, `quota_class`, `period`, `used`, `limit`.

### 8.11 Planning and supply-chain tables (later)

**`farm_plans`**: `farm_id` FK, `name`, `total_area_value` + `area_unit`, `goals` (JSON), `constraints` (JSON), `status`, `provenance` (`computed` for allocations, `ai_generated` for commentary).

**`plan_allocations`**: `farm_plan_id` FK, `enterprise_label`, `protein_source_id` FK, `profile_id` FK, `area_value` + `area_unit`, `rationale`. A database `CHECK` (or a service rule tested in CI) ensures allocations sum to the plan's total.

**`suppliers`**: `name`, `supplier_type` (`seed`, `substrate`, `feed`, `equipment`, `other`), `region_id`, `contact_public` (bool), `submitted_by`, `verification_status`, `provenance`. Directory entries are user-submitted until a reviewer verifies them. The AI lists only entries that exist here.

**`site_conditions`**: `farm_id` FK, `kind` (`soil_test`, `rainfall`, `water`, `climate_note`), `values` (JSON), `unit`, `measured_on`, `source_type` (`user_submitted`, `lab_report`, `external_dataset`), `source_id`.

**`input_prices`**: like `price_observations`, for seed, substrate and other inputs. Same required source, place, date, unit and verification status.

**`transport_options`**: `farm_id` or `plan_id`, `mode`, `from_region_id`, `to_region_id`, `distance_km`, `rate_minor` + `currency` + `rate_unit`, `transit_hours`, `cold_chain` (bool), `submitted_by`, `provenance` (`user_submitted`).

### 8.12 Feedback, buyers and insights (later)

**`taste_feedback`**: `product_id` FK, `consumer_user_id` FK, `rating` (1 to 5), `tags` (JSON: for example texture, flavour, price perception), `comment`, `prepared_as`, `region_id`, `created_at`, `provenance` (`user_submitted`).

**`buyer_profiles`**: `user_id` FK, `business_name`, `buyer_type` (`retailer`, `processor`, `restaurant`, `feed_company`, `other`), `products_wanted` (JSON), `quantity_range`, `region_ids` (JSON), `verification_status`.

**`supply_signals`**, **`demand_signals`**: `protein_source_id`, `region_id`, `period`, `measure`, `value`, `contributors_count`, `computed_at`. A row is only created and shown when `contributors_count` is at or above the configured threshold.

**`product_insights`**: `product_id`, `region_id`, `period`, `average_rating`, `response_count`, `themes` (JSON), `provenance` (`computed` for the numbers, `ai_generated` for the themes).

**`consents`**: `user_id`, `purpose` (`contact_sharing`, `save_analyses`, `signal_contribution`), `granted_at`, `withdrawn_at`. Data only flows into signals when the matching consent exists.

### 8.13 Phase 1 table summary

Created in Phase 1: `users`, `refresh_tokens`, `audit_log`, `farmer_profiles`, `farms`, `countries`, `regions`, `currencies`, `units`, `protein_sources`, `protein_source_names`, `production_profiles`, `sources`, `ai_runs`.

Designed but not created yet: all other tables in this section.

All content tables carry a `provenance` column with the six values from section 3, enforced by a `CHECK` constraint.

## 9. API structure

All new routes live under `/api/v1`. The existing routes keep working exactly as they do now:

| Existing route | Status |
|---|---|
| `GET /api/health` | Kept |
| `POST /api/analyze`, `POST /api/analyze-image`, `POST /api/farmer-guidance` | Kept, same request and response shapes. Also mounted at `/api/v1/...`. New response fields (for example trust labels) are **added**, none removed. |

Conventions: JSON bodies (except image upload), Pydantic schemas, consistent error body `{"error": {"code", "message", "details"}}`, a `lang` parameter or `Accept-Language` for translatable content, pagination with `limit` and `cursor`, and OpenAPI docs at `/docs` (disabled or protected in production).

### AI response shape

Every AI endpoint returns the same envelope, so the interface can render any capability:

```json
{
  "run_id": "…",
  "capability": "farmer.interpret_update",
  "language": "en",
  "claims": [
    {"text": "…", "provenance": "user_submitted"},
    {"text": "…", "provenance": "computed", "inputs": {"day": 7}},
    {"text": "…", "provenance": "verified", "citations": [{"source_id": "…", "passage_id": "…", "quote": "…"}]},
    {"text": "…", "provenance": "ai_generated", "confidence": "Low"}
  ],
  "data": { },
  "evidence": {"passages_retrieved": 0, "note": "No supporting sources found."},
  "limitations": "…",
  "flags": []
}
```

`data` holds capability-specific structured output (for example the identification result, a plan, or a recipe). The existing Vision response keeps its current fields and gains `claims` and `evidence`.

### Endpoints

| Area | Routes | Phase |
|---|---|---|
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` | 1 |
| Users | `GET/PATCH /users/me` | 1 |
| Farmers and farms | `GET/PUT /farmers/me`, `GET/POST /farms`, `GET/PATCH/DELETE /farms/{id}` | 1 |
| Geography | `GET /countries`, `/regions?country=KE&parent=…`, `/units`, `/currencies` | 1 |
| Catalogue | `GET /proteins`, `GET /proteins/{slug}`, `POST /proteins` (propose a new protein) | 1 |
| Production profiles | `GET /production-profiles`, `/production-profiles/{slug}` | 1 |
| Knowledge | `GET /sources`, `GET /sources/{id}`; reviewers create and approve | 1 |
| **AI: protein** | `POST /ai/protein/identify` (same as `/analyze`), `POST /ai/protein/nutrition` | 1 / 2 |
| **AI: guide** | `POST /ai/guide` (same as `/farmer-guidance`) | 1 |
| **AI: assistant** | `POST /ai/ask` (routes to a capability, asks for missing inputs) | 2 |
| **AI: farmer** | `POST /ai/farmer/plan`, `/ai/farmer/cost`, `/ai/farmer/interpret-update`, `/ai/farmer/interpret-alert`, `/ai/farmer/sourcing`, `/ai/farmer/logistics`, `/ai/farmer/market-outlook` | 2 / 4 |
| **AI: consumer** | `POST /ai/consumer/recipe`, `/ai/consumer/compare`, `/ai/consumer/explain` | 3 |
| **AI: market** | `POST /ai/market/summary`, `/ai/market/forecast`, `/ai/market/opportunities`, `/ai/market/updates` | 4 |
| AI feedback | `POST /ai/runs/{id}/feedback` | 2 |
| Cycles and logs | `/cycles`, `/cycles/{id}/logs`, `/costs`, `/harvests`, `/storage-lots` | 2 |
| Farm plans | `/farm-plans`, `/farm-plans/allocate`, `/farm-plans/{id}/allocations/{allocation_id}/assumptions` (built; the AI endpoints are `/ai/farmer/plan` and `/ai/farmer/cost`) | 2 |
| Monitoring | `/devices`, `/readings` (manual entry, CSV upload, later device ingest), `/alerts` | 2 (manual), 5 (devices) |
| Products and nutrition | `/products`, `/products/{id}/nutrition`, `/products/{id}/origin`, `/recipes` | 3 |
| Marketplace | `/listings`, `/listings/{id}/enquiries`, `/enquiries/{id}/messages` | 3 |
| Feedback | `POST /products/{id}/feedback` | 3 |
| Prices | `POST /prices`, `GET /prices` (filters: protein, region, dates, verified only), `/input-prices` | 4 |
| Market data | `/prices/summary`, `/signals/supply`, `/signals/demand`, `/insights/products` | 4 |
| Buyers | `/buyers`, `/buyers/match?lot=…` | 4 |
| Admin and review | `/admin/prices/review`, `/admin/farmers/verify`, `/admin/profiles/review`, `/admin/passages/review`, `/admin/suppliers/review` | 1 and later |

**Anonymous access.** The Vision and Farmer Guide endpoints stay usable without signing in, so current users lose nothing. They gain rate limits, and signed-in users get higher limits. Capabilities that use personal or farm data require sign-in. This is a decision to confirm in review (section 16).

## 10. Authentication and authorisation

### Local development login (Phase 1)

- Registration with email and password. Passwords are hashed with **Argon2id**. Raw passwords are never stored or logged.
- Password rules follow current guidance: minimum length, no forced character classes, rejection of very common passwords.
- **Access token:** a short-lived signed JWT (about 15 minutes), sent in the `Authorization: Bearer` header and kept in memory by the frontend, not in `localStorage`.
- **Refresh token:** random, long-lived, stored **hashed** in the database, **rotated** on each use, revocable. Sent as an `HttpOnly`, `Secure`, `SameSite=Strict` cookie scoped to the refresh route. Reuse of an old refresh token revokes the whole token family.
- **Throttling and lockout:** limits per IP and per account on login and registration. Temporary lock after repeated failures. Failures return the same message whether the email exists or not.
- **Secrets:** the signing key comes from an environment variable. The app refuses to start in production mode with a missing or default key. Nothing secret is committed. `.env` stays in `.gitignore`.

### Cognito readiness

- `AuthProvider` interface with two methods the app depends on: *authenticate a request* (returns a verified identity: provider, subject, email, groups) and *sign out*. `local.py` implements it with the tokens above.
- `users.auth_provider` and `users.auth_subject` already exist, so a Cognito user maps to a row without a schema change.
- The Cognito provider will validate Cognito-issued JWTs against the user pool's public keys, and map Cognito groups to the app's roles. Route code only sees "the current user" and never knows which provider is used.
- Cognito is not set up now. When it is, it is a user pool, which has its own pricing that should be checked then.

### Roles and permissions

| Role | Can |
|---|---|
| `consumer` | Browse, send enquiries, manage own profile |
| `farmer` | Everything a consumer can, plus own farms, cycles, listings, price submissions |
| `reviewer` | Verify prices, approve knowledge and profiles, verify farmers |
| `admin` | Everything, user management |

Every query for private data is filtered by the current user (a farmer can only see their own farms). This is enforced in the service layer and tested explicitly.

## 11. Security and privacy

| Area | Measure |
|---|---|
| Transport | HTTPS in production. HSTS. `Secure` cookies. |
| Input | Pydantic validation at every boundary. Length limits. Control characters stripped (already done for analysis text). Parameterised queries only, through the ORM. |
| Prompt safety | User text is passed to the model as delimited data, never as instructions (already done). Retrieved passages are treated the same way. |
| Uploads | Size and format limits, re-encoding (already done). Add a decompression-bomb pixel limit. Images are not stored. |
| CORS | Explicit origin list from configuration. With cookies in use, credentials are allowed only for those origins. |
| Rate limiting | Per IP and per user, tighter on auth and on Bedrock-backed endpoints, because those cost money. In-memory limits are enough for one process. A shared store is needed if the app runs on several. |
| Errors | Raw upstream error messages (for example from Bedrock) are logged but not returned to users. |
| Personal data | Collect the minimum. Exact farm coordinates are stored but shown publicly only at region level unless the farmer opts in. Phone numbers and emails are never shown to other users by default. Enquiries are relayed through the platform. |
| Consent and rights | Store consent for contact sharing. Provide account deletion and data export. Review Kenya's Data Protection Act 2019 obligations (and those of each later country) before public launch. This is a legal check, not something this document settles. |
| Audit | Security-relevant actions (login, role change, price verification, listing changes) go to `audit_log`. |
| Logging | No passwords, tokens, or full message bodies in logs. |
| Dependencies | Pin versions in a lockfile, and scan them in CI. |
| Backups | Documented SQLite backup routine. Encrypt backups that leave the machine. |
| Marketplace trust | Listings state that they are not food-safety certified. Report buttons. Farmer verification status is visible. |
| AWS | Bedrock access uses the existing role through the standard credential chain. No keys in code, config, or the frontend. IAM stays least-privilege (`bedrock:InvokeModel` for the chosen model only). |

### AI-specific security and safety

| Area | Measure |
|---|---|
| Prompt injection | User text, farm notes, enquiries and **retrieved documents** are all passed as delimited data. The prompt says to ignore instructions inside them. Output is validated against a schema, so a hijacked response cannot add fields or actions. |
| Actions | The AI proposes. The user confirms. The AI cannot write records, send enquiries or change prices on its own. |
| Data minimisation | Prompts contain only the fields a capability needs. Names, phone numbers, emails and exact coordinates are not sent to the model. |
| Permissions | Context is assembled by domain services for the signed-in user. A user can never cause another user's farm data to enter a prompt. This is tested per capability. |
| Citation integrity | Citations must refer to passages actually retrieved in the same run. Invented IDs are discarded and flagged. |
| Regulated and safety content | Pesticide and fertiliser doses, regulatory claims and health claims need a verified, country-scoped source. Allergen and food-safety statements are required parts of recipe and product outputs. Worker-safety notes accompany enclosed-space gas alerts. |
| Abuse and cost | Per-user quotas, per-capability token caps, tighter limits for anonymous users, and monitoring of `ai_runs`. |
| Logging | `ai_runs` stores metadata only. Prompts, responses and images are not stored unless the user explicitly saves a result. |
| Reviewer actions | Verification of prices, farmers, profiles and passages is logged in `audit_log`. |

## 12. Internationalisation and geography

- **Frontend:** all visible text moves to message files (`locales/en.json`, later `locales/sw.json`) accessed through a small translation function. Plurals, numbers, dates and currency use the browser's `Intl` APIs, so formats follow the language and country. No text is built by joining sentence fragments.
- **Backend:** error codes are stable strings, and the frontend translates them. Content with a translation (protein names, recipes) is stored per language, and falls back to English.
- **AI output:** the Vision and Guide prompts gain a language instruction (`Respond in Kiswahili`) when Swahili is selected. Translated AI output is labelled as AI-generated. Safety wording (limitations, lab referral) gets a **human-reviewed** Swahili translation, not a machine one.
- **Countries:** adding a country means adding rows (country, regions, currency, units, markets) and loading country-specific knowledge sources, with no code change. Regulatory content is always scoped to a country, so Kenyan rules are never shown as if they applied elsewhere.
- **Low bandwidth:** system fonts, small bundles (current JavaScript bundle is about 83 KB gzipped), and later, queued offline text updates and optional SMS.

## 13. MVP feasibility on the current environment

### What was verified

- The existing AWS role can invoke the configured Bedrock model. Real calls for image-only, text-only and image-plus-text analysis succeeded in this environment (2.8 to 4.0 seconds each).
- SQLite 3.40 with FTS5 full-text search and JSON functions is available, so a database and a keyword-searchable knowledge store need no new service.
- **Not verified:** that the role can invoke any other Bedrock model, including an embedding model. Nothing in the MVP depends on that.

### Summary by tier

| Tier | Capabilities | What they need |
|---|---|---|
| **A: works now** | P1, P2 (screening), P5, P6 (use), F1 (allocation, costing, explanation), F2 (what to source and check), F3, F6 (manual and CSV), F7 (extraction), F8 (user-set thresholds), F9, F10 (user-entered figures), C1, C2 (labelled estimates), C3 (labelled), C7 (mechanism), M6, M7 (mechanism), S3, S4, S5 | Bedrock (existing), SQLite, user input, and the Phase 1 and 2 code |
| **B: needs a small curated dataset** | P3 and C2 (verified nutrition), P4 and S1 (knowledge corpus), P6 (catalogue review), F1 (grounded suitability), F2 (cited seed regulation), F4, F5 (cited guidance), F7 (expected timelines), F8 (reviewed thresholds), C1 (cited allergen notes) | Source documents with reuse terms checked, reference values, profile ranges, and a **human reviewer** |
| **C: needs external data, integrations, hardware or accumulated real use** | F1 (soil and climate fit), F2 (supplier directory), F5 (automatic soil and rainfall), F6 and F8 (live sensors), F10 (road, distance and rate data), F11 and M3 (forecasts), M1 and M2 (data volume), M4 (buyers), M5, M7 and F12 (content), C7 (content), C4 and C5 (real listings), C6 (feedback volume), P2 (accuracy validation) | Datasets and licences, hardware and a gateway, real farmers, buyers and consumers, expert-labelled images |

### External requirements register

| Requirement | Needed for | Who provides it | Cost note |
|---|---|---|---|
| Source documents (FAO, KALRO, KEBS, KEPHIS, ministry, peer-reviewed) with reuse terms checked | P4, S1, F4, F5, C3 | You or a subject-matter reviewer | Staff time. Check each licence. |
| Verified nutrition values for the first products | P3, C2, C4 | Food-composition tables and publications, reviewed | Staff time. Some databases have licence terms. |
| Reviewer for profiles, passages, prices, farmers | Trust model | A named person or team | Staff time |
| Reviewed production-profile ranges (temperature, humidity, CO2, timelines) | F6, F7, F8 | Reviewer from sources | Staff time |
| Pesticide and fertiliser register and recommendations for Kenya | F5 | The relevant regulator and KALRO | Until loaded, doses stay blocked |
| Soil and rainfall datasets | F1, F5 | Public or institutional datasets, access and licence to check | Possibly free. Needs integration work. |
| Sensors, a local gateway and a way to post readings to the API | F6, F8 live | Hardware you or a partner choose | Hardware cost. I would not use a managed IoT service for the MVP, to avoid recurring cost. |
| Market price feeds (for example a national market information system) | M1, M3 | Terms and availability to be confirmed | Unknown. Until then, farmer-submitted prices only. |
| Distance and transport-rate data | F10 | User-entered for now | A paid map service has per-use charges, so I would avoid it for now. |
| SMS or USSD gateway | Farmers without smartphones | A telecom or aggregator | Per-message cost |
| Expert-labelled photo set | P2 validation | Entomologists, plant pathologists, food-safety staff | Staff time |
| Real farmers, buyers and consumers | C4 to C6, M1 to M5 | Pilot partners | Outreach |

### The cold-start problem

Market intelligence, consumer insight and forecasting are only as good as the data users enter. At launch these views will be **empty or thin**. The design deals with this honestly: it shows how many observations exist and says "not enough data". The demonstration plan (section 14) shows how to present that without faking data.

## 14. Hack the Fork demonstration

### The message

The demonstration shows that AI can assist the **whole alternative-protein value chain**, not only identify an insect from a photo. It follows one fictional producer, **Amina**, with a 20-acre farm near Kisumu, from identification to market. Amina is an illustrative persona. The demo says so.

### Storyline

| Step | What the audience sees | Capability | Data status |
|---|---|---|---|
| 1. Identify | Upload a photo of mealworms with a short description. The report separates what is seen from what is reported and does not diagnose. | P1, P2, P5 | **Live** (built) |
| 2. Plan | Amina enters 20 acres, water, labour and budget. The platform splits the land across enterprises (the totals are computed), then the AI explains trade-offs and what to check. | F1, F2 | **Live.** Allocation arithmetic is computed. Suitability notes are labelled AI suggestions. |
| 3. Cost | Cost lines go in. The platform shows total cost, cost per kg and break-even price, with a sensitivity view. | F3 | **Live**, from numbers typed in the demo |
| 4. Progress | Amina types "Day 7: about 60% germinated, some seedlings pale." The AI extracts the facts, notes what is unclear and asks follow-up questions. | F7 | **Live** |
| 5. Alert | A greenhouse reading of high CO2 is entered (or fed from a **clearly labelled simulated** reading). The alert is explained with checks and a worker-safety note. | F6, F8 | Manual or **simulated, labelled** |
| 6. Harvest and store | Harvest and storage are logged. A lot code links the batch to its farm. | F9 | **Live** |
| 7. Nutrition and recipe | A consumer opens the product. Nutrition shows verified values if loaded, otherwise a labelled estimate. A recipe is generated with allergen and food-safety notes. | C1, C2, C3 | **Live**. Verified values only if the dataset is loaded. |
| 8. Discover and enquire | The consumer sees the farmer, region and lot, and sends an enquiry through the platform. | C4, C5 | **Live** with a demo listing created on stage |
| 9. Feedback | The consumer rates taste. The platform shows the feedback is collected and says how many responses are needed before it summarises. | C6 | Collection **live**. Insight needs volume. |
| 10. Market | Prices are submitted during the demo with source, place, date and unit, then reviewed. Statistics appear with counts and dates. A forecast request answers **"not enough verified data yet"**, with the threshold. | M1, F11, M3 | **Live** for entry and statistics. The forecast guardrail is the point. |
| 11. Close the loop | Demand and price summaries appear in Amina's production recommendation, and farmer supply appears as a market signal when enough farms contribute. | S2, M2, M5 | **Mechanism live**, thin data. Stated plainly. |
| 12. Roadmap slide | Live sensors, climate and soil data, price feeds, Kiswahili, further countries. | | Not shown as working |

### Rules for the demonstration

1. **Never show invented data as real.** Anything typed during the demo is real input. Anything simulated carries a visible "Simulated" badge.
2. **Optional demo dataset.** A synthetic price and consumer dataset would make the market views look richer. It would be a separate demo workspace, watermarked, using the `demo` label, and never mixed with real data. This conflicts with the "never invent market data" principle unless it is clearly separated, so **I will not build it without your approval** (section 16).
3. **Do not claim** validated disease detection, diagnostic accuracy, or accurate price forecasts.
4. **Show the guardrails.** Declining a pesticide dose without a source, and answering "not enough data" for a forecast, are features. They show the platform is trustworthy.

## 15. Roadmap and implementation plan

Effort is relative: **S** is a focused session, **M** is several sessions, **L** is many. The real bottleneck for several phases is **data and reviewers**, not code. Calendar time depends on the team size and the demonstration date, which I do not know.

### Phase 1: Foundation and AI core

| WP | Work | Size |
|---|---|---|
| 1 | Split `main.py` into the layout in section 6 by **moving** code. Add route-level tests that pin the current response shapes first. | M |
| 2 | Core: settings from environment variables, app factory, consistent errors, request logging, rate limiting | S |
| 3 | Database: SQLAlchemy, Alembic, SQLite safety settings, first migration for the Phase 1 tables, tests for foreign keys and constraints | M |
| 4 | Reference data seeds: Kenya, counties (verified against an official list), KES, base units, protein categories and the suggestion list as `protein_sources`, starter production profiles with **structure only** | S |
| 5 | Local authentication: Argon2id, access and rotating refresh tokens, lockout, roles, `AuthProvider` | M |
| 6 | Farmer profile and farm endpoints with ownership checks (including "user A cannot read user B's farm") | S |
| 7 | Source registry with reviewer and admin endpoints | S |
| 8 | **AI core skeleton:** gateway, orchestrator, registry, run recorder, validators (schema, provenance labels, number guard, safety policy), quotas. Register the existing Vision and Guide as capabilities `protein.identify` and `guide.answer` with **no behaviour change**. Add `claims` and `evidence` to their responses without removing any field. | M |
| 9 | Frontend: translation layer (`en`), routes, sign-in and registration, farm profile pages, the AI response renderer with trust labels, integrated into the existing reports | M |
| 10 | Documentation: local run, environment variables, backup, PostgreSQL migration notes | S |

**Done when:** all 31 backend and 29 frontend tests still pass; new tests pass; Vision (all three modes) and the Farmer Guide give the same results as today when tested with real Bedrock, plus trust labels; no new AWS resource exists; no secret is in the repository; anonymous use still works.

**Not in Phase 1:** cycles, plans, costs, monitoring, nutrition, marketplace, prices, forecasts, Cognito, payments, image storage, Kiswahili text.

### Phase 2: Farmer intelligence (the core of the demonstration)

Production cycles driven by profiles, log entries, harvest and storage lots (F9). Farm planner and cost and profitability calculators (F1, F3). Interpretation of written updates, including storage updates (F7). Manual and CSV readings, threshold checks, alert interpretation (F6, F8). Sourcing guidance (F2). Knowledge store with a small reviewed corpus and FTS retrieval (P4, S1). Save a Vision result to a cycle (P7). The `/ai/ask` assistant (S4). AI feedback (S5). **Needs:** reviewed profile ranges and a first set of source documents for the B-tier parts. The A-tier parts work without them.

### Phase 3: Consumer intelligence and marketplace

Products, verified nutrition entry, recipes with safety checks, comparison with computed price per 10 g protein, listings, enquiries with relayed messages, taste feedback, product source and origin (C1 to C7). **Needs:** nutrition data and allergen sources for the first products, and real or demo listings.

### Phase 4: Market intelligence

Price submission and review, statistics, supply and demand signals, buyer profiles and matching, logistics comparison, forecast gate and simple forecasts, product recommendations, market updates, and the farmer market and taste outlook (M1 to M5, M7, F10 to F12). **Needs:** real price submissions, reviewers, and buyers. Forecasts appear only when the threshold is met.

### Phase 5: Integrations and scale

Sensor ingestion, soil and climate datasets, price feeds, Amazon Cognito, PostgreSQL, deployment, Kiswahili with reviewed safety wording, further countries, and validation against an expert-labelled image set.

### Demonstration-critical path

If the demonstration date is near, the shortest route is: **Phase 1** (work packages 1 to 3, 5 and 8, with 9 trimmed to what the flow needs), then the **Phase 2 core** (F1, F3, F7, F8 with manual readings, F9), then **thin slices** of Phase 3 (nutrition, recipe, one listing, one enquiry) and Phase 4 (price entry and statistics with the forecast guardrail). This reaches every step of the storyline in section 14 with honest data labelling. I would confirm this route with you before starting.

## 16. Open questions and risks

### Open questions

1. **Uncertain readings of your notes.** Please confirm or correct these (details in Appendix A):
   - (a) The top table pairs items row by row ("Price" with "Info e.g. 21% weight"). I read it as two separate lists, so the pairing does not change the design.
   - (b) "Pesticide, Fertilizers, Soil and rainfall" are read as the three parts of farming technique. Either reading gives the same capabilities (F4, F5). Only the screen grouping would change.
   - (c) "Prediction market" is read as **market prediction** (price and demand forecasting), not a betting-style prediction market.
   - (d) "21% weight in protein (FAO)" is read as an example of how product information is displayed. I cannot verify the figure or which product it describes. Which product and which FAO document did you have in mind?
2. **Demonstration date and team.** Your notes are dated 27/11/26, the same date as the repository's latest commits, so the demonstration may be very close. When is it, and who else is building or reviewing? A near date means the demonstration-critical path in section 15. This decides whether to take the demonstration-critical path.
3. **Synthetic demo data.** May I build a clearly separated, watermarked demo dataset for the market and consumer views? Default: no.
4. **Anonymous Vision and Guide.** Keep open with rate limits (my plan), or require sign-in?
5. **Packages (adds dependencies):** SQLAlchemy, Alembic, `argon2-cffi`, `PyJWT`, and a rate-limiting approach. I would keep to these.
6. **Email verification and password reset.** Skip for development (log reset links locally), and add Amazon SES at production time (per-message cost)?
7. **Reviewers.** Who can review production profiles, source passages, prices and farmers? Without one, B-tier content stays empty.
8. **First knowledge documents and first nutrition data.** Which FAO, KALRO, KEBS and KEPHIS documents first, and which proteins (for example crickets, mealworms, grasshoppers, soybeans, cowpeas, mushrooms, spirulina) should have verified nutrition values first?
9. **Seed data source.** Do you have a preferred official source for Kenya's counties and units?
10. **Saved analyses.** May signed-in users save a Vision result (without the image) to a farm's history?
11. **Pesticide and fertiliser guidance.** Agreed that doses and product advice stay blocked until verified, country-scoped sources are loaded?

### Risks

| Risk | Mitigation |
|---|---|
| The AI overstates what it knows | Server-set trust labels, the number guard, the regulated-content policy, evaluation sets, and visible "AI suggestion" labelling |
| Fabricated or misattributed citations | Citations must match retrieved passage IDs. The quote is shown. A feedback control on every claim. |
| Too much scope for the demonstration | Tiering (section 5), the demonstration-critical path, and Phase 1 kept narrow |
| Cold start: empty market and consumer views | Honest "not enough data" states, real entry flows, and an optional clearly separated demo dataset only with approval |
| Unsafe agrochemical, allergen or gas guidance | Verified, country-scoped sources only. Required safety notes in outputs. Doses blocked. |
| Disease screening mistaken for diagnosis | Existing safeguards kept, no accuracy claims until validated, laboratory referral built into every report |
| Reviewer bottleneck | Name reviewers early. Ship structure first, content as it is approved. |
| Personal data exposure | Minimal collection, relayed enquiries, consent records, per-capability permission tests, no personal data in prompts |
| Cost growth from open AI endpoints | Quotas, token caps, rate limits, and monitoring of `ai_runs` |
| The monolith becomes tangled | Domain boundaries, service-only imports, import-boundary tests |
| SQLite limits | One process, WAL mode, and a tested PostgreSQL path before production |
| Splitting `main.py` breaks working behaviour | Move before changing, pin response shapes with tests first, keep all existing tests |

## Appendix A. Traceability from the project notes

Notes dated 27/11/26, typed from the handwritten page. "Tier" is defined in section 5.

### Top section

| Note item | How it is read | Capability | Tier |
|---|---|---|---|
| Price | Prices of products and inputs, with source, place, date and unit | M1, C4, F2 | Mechanism **A**, data **C** |
| Info, e.g. "21% weight in protein (FAO)" | A product information card: protein as % by weight (with its basis) and a source citation. **The figure is an example of the format. It is not asserted for any product.** A value is shown only if a reviewer has approved it from a cited source. | C2, P3 | **B** |
| Source | Both meanings: where to source seed and inputs, and where a product comes from | F2, C7 | **A** / **B** / **C** |
| Cost of production | Cost lines, totals, per-unit cost, break-even | F3 | **A** |
| Demand | Demand signals from enquiries, searches and verified prices | M2, F12 | Mechanism **A**, data **C** |
| Greenhouse, update | Greenhouse updates by written report, manual or CSV reading, later sensor | F6, F7, F8 | **A** (live sensors **C**) |
| Update, market | Market updates for farmers and buyers | M7 | Mechanism **A**, data **C** |
| Farming techniques | Cultivation, pesticide, fertiliser, soil and rainfall | F4, F5 | **A** / **B** |
| Recipe | Recipes and preparation | C1 | **A** |
| Taste | Consumer taste and preference feedback | C6, F12 | Collection **A**, insight **C** |
| Product | Product discovery, comparison and source | C4, C7 | **A** / **C** |
| Prediction market | Read as market prediction: price and demand forecasts with uncertainty | F11, M3 | **C** |
| Consumer portal, Farmer portal, Market | The three interfaces | Sections 5, 6 and 9 | |

### Farmer portal

| Note item | Capability | Tier |
|---|---|---|
| Market predict price and taste | F11 (price, gated), F12 (taste as reported feedback) | **C** |
| Source: seed | F2 | **A** / **B** / **C** |
| Cost of production | F3 | **A** |
| Means of transportation | F10 | **A** with user-entered figures |
| Farming technique: (i) pesticide | F5. Doses and product advice are blocked until a verified, country-scoped source is loaded. | **B** |
| Farming technique: (ii) fertilisers | F5. Same rule. | **B** |
| Farming technique: (iii) soil and rainfall | F5, `site_conditions`. User-entered values now, datasets later. | **A** / **C** |
| Greenhouse | F6 | **A** (live sensors **C**) |
| Text progress of storage | F7 (storage updates), F9 | **A** |
| Update via text, e.g. day 7 germination | F7 | **A** (expected timelines **B**) |
| Greenhouse: CO2 was too high | F8, from a sensor alert or a written report | **A** |
| How to farm, e.g. 20 acres to subdivide | F1 (allocation and costing), F4 (techniques) | **A** / **B** |

### Consumer portal

| Note item | Capability | Tier |
|---|---|---|
| Recipe | C1 | **A** |
| Source: from farmer | C7, C5 | Mechanism **A**, content **C** |
| Info: 21% weight | C2 (see the note in the top-section table) | **B** |
| Nutritional benefit | C3 | **A** / **B** |
| Connect direct to farmer | C5 | Mechanism **A**, content **C** |

Every item in the notes now maps to at least one capability. Nothing in the notes is left out.
