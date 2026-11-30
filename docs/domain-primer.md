# Domain primer: how a dairy recall works

What an architect needs to know before designing. General EU industry practice; details vary by retailer and country.

## Who raises the alert

Most alerts come from the dairy itself.

- **Own checks:** swabs of equipment and drains, and finished-product tests. Most dairy listeria findings come from the companies' own checks rather than from official controls.
- **Official controls:** the authority samples at the plant, at retail or at the border.
- **Retailers:** their own testing programmes, mainly on private label.
- **Public health:** patients linked to a food by genome sequencing, sometimes weeks later.
- **Suppliers:** an ingredient or packaging recall.
- **Consumers:** mostly visible problems such as foreign bodies, spoilage or wrong labels. Not listeria.

## Why product is already in the market

- A first presumptive listeria result usually takes days, not hours; fresh products cannot wait.
- A negative test on a few samples does not prove a lot is clean.
- Much testing is of the environment. A positive swab on a slicer raises a question about every lot that crossed it since the last valid cleaning, and those lots have shipped.
- Listeria grows at fridge temperature.

So the job starts after the fact: which lots shared the exposure, where are they, and which can be excluded with evidence.

## The law

- **Regulation (EC) No 178/2002, Article 18:** every operator must know who supplied it and whom it supplied ("one step back, one step forward").
- **Article 19:** with reason to believe a food is unsafe, the operator withdraws it and informs the authority immediately; if it reached consumers, it informs them and recalls.
- **Commission Implementing Regulation (EU) No 931/2011:** for animal-origin food, lot identification, quantities and dispatch dates are recorded per delivery.
- **RASFF** (Rapid Alert System for Food and Feed): the EU network between national authorities. Only an authority files a notification; the company informs its authority (Fødevarestyrelsen in Denmark). The UK and Gulf markets are outside RASFF and have their own rules.

## Identifiers

| Identifier | Assigned by | Where |
|---|---|---|
| Product code (GTIN) | The brand owner: the dairy for its brands, the retailer for private label | Barcode on the pack |
| Lot number and date (use-by or best-before) | The dairy, at production | Printed text on the pack, usually not in the barcode |
| Case label | The dairy | Barcode that can carry lot and date |
| Pallet number (SSCC) | Whoever builds the pallet | Pallet label |

"Product code + lot" is the recall key. GS1 is the standards body; EPCIS is its standard for sharing movement events. Retail is moving to 2D barcodes that carry lot and date (GS1's 2027 programme).

## The three links to keep

| Link | Answers | Lives in |
|---|---|---|
| Lot → what went into it | Milk, ingredients, packaging | MES and ERP |
| Lot → what it touched | Line, vat, brine, slicer, filler, between which cleanings | MES, cleaning and maintenance logs, sometimes paper |
| Lot → where it went | Cases, pallets, shipments, customers | WMS and ERP |

The chain: farm → tanker (mixes farms) → silo (mixes tankers) → pasteuriser → vat → brine → ripening → cutting and packing → case → pallet → shipment.

Listeria usually enters after pasteurisation, from shared equipment. The link between affected lots is "same equipment between two cleanings", which sits in the second row and is the weakest record.

## Signals

| Where | Signal |
|---|---|
| Milk intake | Tanker temperature, antibiotic test, composition |
| Pasteuriser | Temperature and holding time, diversion-valve events |
| Cleaning (CIP) | Temperature, chemical concentration, flow, duration |
| Process | Vat acidity curve, brine salt and temperature |
| Hygiene zones | Air pressure difference, humidity, door openings |
| Packing | Metal detector and X-ray rejects, label vision check, seal check |
| Cold chain | Room and truck temperature, door events |
| Not sensors | Maintenance jobs; trends in environmental swab results |

No sensor detects listeria. Signals show conditions; combinations matter.

## Farms

Pasteurisation removes the bacterial hazards from raw milk. Farms matter for hazards heat does not destroy (aflatoxin from feed, antibiotic residues, dioxins), for raw-milk cheeses, and after a pasteurisation failure.

## Retailers

- On notice, they block distribution centres, block the checkout, clear shelves and publish a notice.
- The checkout barcode has no lot, so many can only block a product or date range. Recalls widen for that reason.
- They require a certified scheme (BRCGS, IFS, FSSC 22000) and an annual traceability test, charge back recall costs, and score suppliers.

## What history shows

- Recall scope is often unstable: the first list of a recall is often widened or narrowed as evidence arrives.
- Notifications are often updated later, for example with another country the product reached.
- Downstream execution fails on its own: recalled product has been found still on sale.

This primer is general background for designing the software, not food-safety advice.
