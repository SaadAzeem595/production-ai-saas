# Grounded nutrition knowledge and calculation engine

**Status** Pending implementation approval

## Current behavior

[src/tools.py](../../src/tools.py) `NutrientAnalysisTool.analyze_image` asks the vision model for portion size, calories and macros. [src/crew.py](../../src/crew.py) `NourishBotAnalysisCrew.kickoff` parses that output and `NourishBotRecipeCrew.kickoff` asks for recipe calorie estimates. [src/models.py](../../src/models.py) contains permissive nutrition defaults and [ui/__init__.py](../../ui/__init__.py) renders those values. The checked-in active path has no verified lookup or calculation layer. [README.md](../../README.md) identifies RAG as a future improvement. The watsonx code is an inference adapter and there is no active retriever or vector-store integration in the inspected application paths.

Preserve V1 through its immutable source reference. For the V2 path, reuse [the structured response contract](structured-ai-response-spec.md), [the planned food composition repository](supabase-persistence-spec.md) and the existing workflow runner. Both upstream specifications are pending implementation. Develop and test the calculation core with isolated source fixtures before application integration.

## Data sources and provenance

| Source | Proposed use | Approval evidence |
| --- | --- | --- |
| USDA FoodData Central Foundation Foods and SR Legacy | Primary candidates for branded-independent ingredient composition and source-reported nutrient values. Record each data type separately. | Verify the current release, official field definitions, energy and macro nutrient IDs, unit conventions, derivation metadata, and reuse terms before ingest. [FoodData Central documentation](https://fdc.nal.usda.gov/data-documentation/) |
| USDA Food and Nutrient Database for Dietary Studies via FoodData Central | Prepared-food and source-specific gram portions where the record matches the identified preparation. | Confirm dataset revision and portion mapping. Mark survey/derived or calculated values according to source metadata. [FoodData Central data downloads](https://fdc.nal.usda.gov/download-datasets/) |
| Pakistani food composition references and reviewed regional recipes | Evaluate national or regional tables listed by FAO/INFOODS for appropriate local records. If rights or reference data are unavailable, support locally relevant aliases and curated, permission-cleared recipe variants built from verified ingredient records. | Confirm the actual table publisher, edition, methods, nutrient definitions, access, permission to redistribute, and per-record citation. A listing is discovery evidence and does not establish a reuse license. [FAO/INFOODS Asia directory](https://www.fao.org/infoods/infoods/tables-and-databases/asia/en/) |

Source pages could not be reached during the planning audit. Treat licensing, release identifiers and source field mappings as validation gates before intake. Do not claim a food record is verified or measured without its documented provenance.

For the first regional set, review distinct preparations for foods such as plain atta chapati/roti, a named daal preparation, chana, and a specific biryani variant. Index Urdu and Roman Urdu aliases where reviewed. Keep variants separate when recipe, cooking fat, dilution or yield matters. A locally calculated prepared dish requires documented ingredient masses, matching raw/cooked source records, and measured cooked yield or a clearly declared serving basis. Label recipe-derived values as estimates and preserve ingredient and yield citations. If no trustworthy record or recipe is available, return unavailable.

## Search, records and calculation

- Reuse the proposed `food_composition` source identity of `(source_code, source_record_id, source_revision)` and the stable internal food version ID. Add aliases and source-reported serving gram weights where required. Record food name, preparation state, source date/revision, access or redistribution terms, and source reference. Preserve per-nutrient derivation and unit information where it varies within a record.
- Normalize names and aliases for search. Rank exact matches and prefer explicitly selected preparation and food form. Return bounded candidates with preparation and provenance. If plausible matches differ materially, ask for confirmation. A language-model label is a search query. It does not establish a record ID or recipe variant.
- Normalize energy to kcal and protein, carbohydrates and fat to grams per 100 g of edible portion. Record whether carbohydrate definitions are compatible across sources. Validate source units, exact conversions and finite nonnegative numeric values. Represent missing or incompatible nutrients as null with a reason. Explicit measured zero remains zero. Store source values separately from provenance labels such as measured, source-calculated, recipe-derived and unknown.
- Accept validated positive mass or documented source-specific serving counts. Convert compatible mass units deterministically. Require a food-specific gram weight for household portions and a verified density or explicit mass before converting from a volume. A guessed photo portion is a separate, explicitly estimated input subject to confirmation and is never labeled measured.
- Scale each nutrient with `value_per_100g × edible_mass_g / 100` using decimal arithmetic. Sum ingredient values after scaling and round for display only. Select energy directly from the verified source in the first slice. Require matching food form and recipe basis, and avoid applying a raw nutrient profile directly to a cooked yield without a justified method. Propagate unknowns to meal totals. Any separately labeled known subtotal must include coverage and cannot stand in for the total.
- Use a bounded, source-version-keyed cache for public food records and optional catalog query results. Validate results before caching. Invalidate on source promotion or expiry and tag data with revision and retrieval time. Serve a permitted cached revision on upstream outage only while its use is allowed and clearly identified. Keep user-specific queries, profile data and private recipe contexts out of shared caches. Handle an empty cache or unverified data with an explicit unavailable outcome.

## CrewAI and explanation boundaries

Expose reusable `search_food` and `calculate_nutrients` tools with typed inputs and outputs, and wire them into the current recipe and analysis runners. Vision proposes food candidates and observes uncertainty. It does not emit accepted calorie or macro values. The deterministic calculator takes resolved record IDs and quantity bases, and its validated result goes directly to the UI adapter. Recipe generation can propose ingredient names and directions. Display nutritional totals only for validated quantities and confirmed source matches. Use the structured workflow outcomes for ambiguous foods and provider failures with typed source or calculation reason codes.

Any later explanation retriever may provide serving context or general nutrition information with citations. Keep that content untrusted and outside numeric lookup, unit conversion and aggregation. Explanations cannot overwrite measured data or perform calculations on unverified claims. Reuse the existing runner and provider adapters for recognition and explanation.

## Implementation and verification plan

1. Verify primary source terms and pick pinned testable data revisions. Define nutrient ID mappings and source coverage, select verified regional records or permission-cleared recipes, and preserve fixture attribution.
2. Implement typed catalog records, the source importer and repository, bounded search, deterministic normalization and calculation, and a version-aware cache. Add only needed repository migrations. Keep source fetching optional at runtime by using versioned ingested data where possible.
3. Add workflow and rendering adapters for grounded numeric values and explicit unknowns. Preserve original V1 prompts and behavior at the baseline ref. Mock model transport in regressions and verify that model-supplied nutrient values never flow into the V2 factual result.
4. Run unit tests for positive and invalid quantities, serving conversions, portion scaling, explicit zero versus missing values, partial totals, unresolved variants, and unavailable sources. Add repository and tool integration tests for versioned ingest, aliases, ambiguous matches, cache invalidation, stale source handling, and prepared local food provenance. Use source-licensed fixtures or clearly marked synthetic arithmetic fixtures, and capture exact test commands and results.

## Update strategy and acceptance

Pin imported releases and record source digests, mappings and rejected rows. Review the rights, nutrient units, record identity changes and regional variant coverage before promotion. Publish a new verified revision side by side and invalidate the active catalog cache on promotion. Retain historical revisions referenced by meal results where the license and retention policy allow. Roll back the active catalog pointer if a revision fails validation.

Acceptance requires at least one verified food composition source, regionally relevant records with explicit provenance, correct deterministic calorie and macro scaling, supported serving conversions and clear ambiguity or unavailable states. The same resolved record and portion reproduce the same result across runs. Report source coverage, permissions and method limitations, including photo portions, food preparation variability and missing nutrients.
