# Catalog Distribution Hardening

Replaces the stock `JsonObject -> Dataset` transformer of the Federated Catalog, so one bad entry from a provider no
longer fails that provider's whole catalog crawl, and the descriptive fields of the distributions survive.

## Behavior

- A distribution without `dcat:accessService` or `dct:format`, or one the stock `Distribution` transformer rejects, is
  skipped with a warning naming the entry; the rest of the dataset stays.
- A dataset left without a valid distribution is kept with an empty list (a warning names each skipped entry).
- A dataset that fails for another reason (for example an invalid policy) is skipped with a warning; the other
  datasets of the provider stay. A small `JsonObject -> Catalog` transformer drops the skipped ones, because the stock
  one adds them as `null`.
- The stock `Distribution` keeps only `format` and the id of `accessService`. When an entry carries anything else
  (title, description, `mediaType`, license, `edc:sourceDistribution`, `accessURL`, the full `accessService`), the
  valid entries are stored whole as the dataset's `dcat:distribution` property (plain Java types): the output
  transformer prefers that property to the `Distribution` list, so the catalog API returns the entries unchanged.
  Entries with only the stock fields give exactly the stock output, so a catalog from a plain EDC provider is the same
  as with an unmodified Federated Catalog. Nothing depends on our own fields.

## Registration order

The registry takes the first transformer for a type pair, so this extension must initialize before the stock
`FederatedCatalogCacheExtension`. It declares `@Provides(ParticipantIdMapper.class)`, a service the stock extension
injects, which forces that order (the order of `META-INF/services` is not reliable).

At startup the extension logs, under the prefix `[Catalog Distributions]`, either `Active: ...` or a severe
`NOT active: ... is handled by <class>` (after an EDC upgrade or a change of the module order). Check for it after
every upgrade.

The module is part of the `dcp` launcher in both persistence modes.
