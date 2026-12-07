/* Individual city plans are geographic, editable data, never SVG screen coordinates.
 * Crownreach (world hex 15,27): sea west/northwest, wooded land inland,
 * routes to Elderhaven NE and Goldenhaven/Elderridge E (shared exit).
 * The local streets and headland are an authored interpretation at city scale. */
export const CITY_SERVICE_NAMES = {
  cityhall:"Quests", church:"Church", training:"University", market:"Market",
  bounties:"Bounty Board", companies:"Companies", tavern:"Tavern", job:"Occupation",
  armory:"Armory", mercenary:"Mercenary Jobs", "training-yard":"Training Yard",
  "caravan-contracts":"Caravan Contracts", track:"Track", harbor:"Harbor",
};

import {CITY_LAYOUTS} from "./city-layout-data.mjs";
export {CITY_LAYOUTS};
export const CROWNREACH = CITY_LAYOUTS.crownreach;
