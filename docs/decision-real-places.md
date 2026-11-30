# Decision: real places on the Denmark map

Decided on 12 November 2026, for the first geographic map of Denmark (a page of the plant simulator, not published). The digital twin's map keeps the same principle: real places, invented figures, no real company.

1. The map uses real places: real towns and real logistics sites. On that first map each farm point was an OpenStreetMap farmstead.
2. Milk volumes, lots, trucks, alarms and every other figure stay invented.
3. No real company, retailer or brand name is shown. A site shows a generic role and its town, for example "Retailer distribution centre · Køge".
4. A farm is labelled with its code (F-0388 and so on) and the nearest village. No owner or family name is shown, and the livestock register is not used.
5. The map carries a line that says which parts are real and which are invented, and the credit "© OpenStreetMap contributors".

This narrows the rule "synthetic data only" for place names and locations only.

A page that loads a live background map is allowed; the map tiles then come from the internet.

In the digital twin the farms are synthetic: each farm stands near a real village of the collection area, moved by a seeded offset, and has an invented name made from the village (`backend/twin/twin_assumptions.json`).

## A later change of wording

On 30 November 2026 the wording was changed: the twin's map note says "Villages are real places. Farms, milk, lots and alarms are synthetic.", the data file (`frontend/data/geo-places.js`) labels the dairy "A fictional dairy, placed near Fredericia for the map", and no real company is named.
