# SPARQL Updates
Several SPARQL update queries have been designed to improve the performance of the graph with high overhead queries - specifically those involving a large number of geospatial operations.
The following set of update queries should be run during off-peak hours, when updates are made to the graph:

* amenityLocatedInAdministrativeArea batch update.rql
* buildingLocatedInAdministrativeArea batch update.rql
* cityWide_hasWalkabilityScore.rql
* adminArea_hasWalkabilityScore.rql

**To do:**
An automated update script could be implemented in the future that is triggered on an event- (e.g. update of certain graphs) or time-basis.
When values change, it will also be important to update any associated temporal properties (e.g. for indicator validity).

# Status
*last-run date for each update query*

# How To
*special instructions if the query needs to be parameterized*