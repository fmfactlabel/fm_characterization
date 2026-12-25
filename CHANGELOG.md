# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.9.0] - 2026-12-25

### Added

- SMT analysis with Z3 for models with numerical, string or aggregate constraints.
- _Configurations_ distinguishes the Boolean configurations from the real ones.
- New metric: _Unbounded features_.
- Progress bar while the fact label is generated, in both the Flask and the browser versions, and while the browser version loads.
- New configurable options:
  - Zebra striping: alternating row background colors.
  - Toggle percentages: hide or show the ratios.
  - Ratio bars: a small bar for the ratio of each property.
  - Metric selector: choose which metrics the label shows.
- Time limit for the analysis, `FMFACTLABEL_TIMEOUT` (30 seconds by default). Large models no longer block the fact label.
- An invalid model is explained in the error message, for example a text without quotes.
- Automatic tests.

### Changed

- Modern look & feel.
- The dialog of a metric shows its values as a list, and its size and ratio in the title.
- Flamapy is updated to version 3.0.0.dev3.
- Faster analysis: SAT answers first and the BDD is compiled only once.
- _Mandatory features_ and _Optional features_ are now part of _Solitary features_, and their ratio is over them.
- _Solitary features_ no longer include the root feature.
- The ratio of _Mutex groups_ and _Cardinality groups_ is over _Feature groups_, as in the other groups.
- _Total variability_ and _Partial variability_ of non-Boolean models are always about their Boolean configurations.
- _Partial variability_ is over the 2^n combinations of the variant features, instead of 2^n - 1: it is never more than 100%.
- The Flask and browser versions share the same code (`fmfactlabel.service`). The browser version now also keeps the author, year, reference, domain and keywords of the form.
- The JSON file is written in UTF-8, without escaping special characters.
- D3.js and Bootstrap are updated.
- The dependencies of the server are the extra `web` of the package: `pip install ".[web]"`.
- The server runs with gunicorn and the application is `flask_app:app`, in the `web` folder. Existing deployments must update their service (see [deployment](deployment/README.md)).

### Fixed

- _Mandatory features_ and _Optional features_ listed the parents instead of the features.
- _Solitary features_ missed the features whose parent also has a feature group.
- _Median absolute deviation_ was the mean of the deviations.
- _Features in constraints_ counted the attributes as features. Now an attribute involves its feature.
- _Features in constraints_ and _Attributes_ were listed in a different order each time.
- Models with few Boolean configurations but large numerical domains never finished.
- Fact labels from a URL.
- Results lost when the server sent them in several chunks, and server errors that were not shown.
- Error with numbers of configurations of more than 4300 digits.
- Docker image.

### Security

- The server no longer runs with the debugger enabled.
- Uploaded files are stored in a temporary folder, whatever their name is.
- Only http and https URLs are accepted.

### Removed

- App version from the URL.
- Error pages for the timeout and the version: errors are shown in the application.
- Unused packages of the browser version.

## [1.8.2] - 2026-03-01 

### Changed

- Update Flamapy and UVLParser to version 2.5.0.

## [1.8.1] - 2025-09-29 

### Changed

- Update UVL parser version.

## [1.8.0] - 2025-07-24 

### Added

- Deploy WASM web-based version of FM Fact Label.
- Generate a fact label from a URL of a feature model.
- _Language level_ new metadata for feature models.
- Support for feature models specified in JSON.
- Support for feature models specified in AFM (old FAMA tool).


### Changed

- Update Flamapy to version 2.1.0.dev0.
  
### Removed

- Usage statistics: Location of the generated fact labels.
- Examples of feature models (they are available in UVLHub).
  
## [1.7.0] - 2024-11-28

### Added

- Usage statistics: Location of the generated fact labels.
- Privacy message with terms and conditions of the service.

### Fixed

- _Partial variability_ metric when there are no variant features.

## [1.6.0] - 2024-11-11

### Added

- Light fact label option. A version excluding some analytical metrics (i.e., no BDD analysis).
- Deployed version of the tool in the URL.
- Support for Glencoe feature models.
- About information about the tool.
- This CHANGELOG file.
  

## [1.5.0] - 2024-10-31

### Added

- Support for uploading a previous calculated characterization in JSON.
  
### Fixed

- _Mode_ calculation in _Configuration distribution_.
- Round values for _Mean_ and _Median_ in _Configuration distribution_.


## [1.4.0] - 2024-10-29

### Added

- New metrics for non-logical constraints (e.g., arithmetics and aggregations).

### Fixed

- _Total variability_ metric.
  

## [1.3.0] - 2024-10-14

### Added

- New structural metrics for _Typed features_ and _Feature Cardinalities_.


## [1.2.0] - 2024-10-09

### Added

- 13 new analytical metrics (not structural).
- Save label as PDF.
- Modal show properties' values and copy utility.

### Fixed

- _Solitary features_ metric.
  
### Changed

- Improve organization of properties in the label.
- Renamed _Valid_ analytical metric operation to _Satisfiable_.


## [1.1.0] - 2024-10-04

### Added

- 6 new metrics about attributes.
- 4 new metrics about constraints.

### Changed

- Improve calculation efficiency. All metrics are computed in a single traverse of the feature tree.

### Removed

- An irrelevant metric: _Median depth of tree_.
- A duplicated metric: _Max depth of tree_ that was the same as _Depth of tree_.


## [1.0.0] - 2024-02-15

Original version as published [SPLC'22](https://dl.acm.org/doi/10.1145/3503229.3547025).