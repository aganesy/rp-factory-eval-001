Before marking a PR Ready, run every new or changed test and all affected tests.
Run bash .github/pr-factory/hourly.sh for session authentication changes.
For Git target detection or shared helper changes, run bash .github/pr-factory/full.sh
to include the temporary Git repository integration test. Run the full script if
the affected scope is unclear. The hourly script picks up new unit tests
by itself. Exclude a new integration test there.
