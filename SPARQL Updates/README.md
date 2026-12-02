# SPARQL Updates
Several SPARQL update queries have been designed to improve the performance of the graph with high overhead queries - specifically those involving a large number of geospatial operations.
The following set of update queries should be run during off-peak hours, when updates are made to the graph:

* amenityLocatedInAdministrativeArea batch update.rql: populates the cdt:locatedInAdministrativeArea relationship between amenity or service instances and administrative areas, based on geospatial containment. For efficiency, the query is designed to be run independently for each specified administrative are class, with batches of amenity/service classes.
* buildingLocatedInAdministrativeArea batch update.rql: populates the cdt:locatedInAdministrativeArea relationship between building instances and administrative areas, based on geospatial containment. For efficiency, the query is designed to be run independently for each specified administrative are class.
* cityWide_hasWalkabilityScore.rql: computes and populates the cdt:hasWalkabilityScore for a specified city. For efficiency, the query is designed to be run independently for each specified amenity/service class.
* adminArea_hasWalkabilityScore.rql: computes and populations the cdt:hasWalkabilityScore for a specified class of administrative areas. For efficiency, the query is designed to be run independently for each specified amenity/service class. 

**To do:**
An automated update script could be implemented in the future that is triggered on an event- (e.g. update of certain graphs) or time-basis.
When values change, it will also be important to update any associated temporal properties (e.g. for indicator validity).

# Status
*last-run date for each update query*
* amenityLocatedInAdministrativeArea batch update.rql: 
* buildingLocatedInAdministrativeArea batch update.rql: 30/Nov/2026
* cityWide_hasWalkabilityScore.rql: 
* adminArea_hasWalkabilityScore.rql: *not yet run*


# How To
*instructions for running updates*
Most queries are parameterized and must be instantiated to be run. Refer to the code comments for details.