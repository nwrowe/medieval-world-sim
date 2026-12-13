import assert from "node:assert/strict";
import { createEconomyViews } from "../src/medieval_world_sim/web/static/economy-views.mjs";
import { createEconomyActions } from "../src/medieval_world_sim/web/static/economy-actions.mjs";

const actor = "hero";
const state = {
  actor_id: actor, player: { city: "crownreach",
    work: { manual: 12, intelligence: 14, endurance: 10, shifts: 2 } },
  gear: [{id: 7, kind: "sword", quality: 77}],
  economy: {
    industries: [{id:"bakery",inputs:{grain:2},outputs:{bread:3},
      products:[{id:"bread",inputs:{grain:2},outputs:{bread:3}},
        {id:"meal",inputs:{bread:1,meat:1,vegetables:1},outputs:{meal:2}}]}],
    goods: ["bread", "grain"],
    owned: [{
      id:"river_bakery",city:"crownreach",industry:"bakery",product:"bread",gold:120,
      inventory:{bread:3},equipment:[],employees:[],job_offers:[],
      facility_level:1,shifts_completed:1,perks:[],
      quality:{effectiveness:45,stars:3},daily_revenue:10,daily_units_sold:2,
      can_manage:true,
    }],
    candidates:[{id:"hero",name:"Hero"}],
    jobs:[{company_id:"river_bakery",industry:"bakery",city:"crownreach",
      wage:{gold:3,item:null,quantity:0},can_shift:true,ready_minutes:0}],
    job_offers:[],
    listings:[{id:5,seller_id:"other",seller:"Other player",
      company:false,item:"bread",quantity:2,unit_price:7,
      gear_id:null,can_cancel:false}],
    market_sources:[{id:"hero",name:"My inventory"},
      {id:"river_bakery",name:"river_bakery (company)"}],
  },
};

const enc = x => String(x ?? "").replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;").replaceAll('"', "&quot;");
const ctx = {
  getState: () => state, esc:enc,
  pretty: x => String(x).replaceAll("_", " "),
  money:x=>String(x)+" g",
  button:(title, attrs)=>'<button '+attrs+'>'+enc(title)+'</button>',
  disabled:flag=>flag?" disabled":"",
  isBusy:()=>false,
  heading:(_,title)=>'<h2>'+title+'</h2>',
  panel:(title,_,body)=>'<section><h3>'+title+'</h3>'+body+'</section>',
};
let section = "overview";
ctx.getCompanySection = () => section;
const views = createEconomyViews(ctx);
assert.match(views.renderCompanies(), /river bakery/);
assert.doesNotMatch(views.renderCompanies(), /Found a company/);
section = "stock";
assert.match(views.renderCompanies(), /company-stock/);
section = "staff";
assert.match(views.renderCompanies(), /job-offer/);
section = "production";
assert.match(views.renderCompanies(), /company-product/);
assert.match(views.renderCompanies(), /Produce/);
assert.match(views.renderCompanies(), /value="meal"/);
section = "ownership";
assert.match(views.renderCompanies(), /company-dissolve/);
assert.match(views.renderEmployment(), /Work shift/);
assert.match(views.renderEmployment(), /<div class="stack">/);
assert.match(views.renderStalls(), /Player market/);
assert.match(views.renderStalls(), /Other player/);
assert.match(views.renderStalls(), /listing-buy/);

// A pure input dispatcher receives no credentials and only submits a vetted
// command shape to the existing authenticated action() helper.
const sent=[];
const actions=createEconomyActions({
  getState:()=>state,
  getRoot:()=>({querySelector:()=>null}),
  action:(name,params)=>sent.push({name,params}),
  notify:()=>{throw Error("Unexpected notification");},
});
const target=(econ,company)=>({
  dataset:{econ,company},closest:()=>null,
});
assert.equal(actions.handleEconomyClick(target("job-shift","river_bakery")),true);
assert.deepEqual(sent.pop(),{name:"shift",params:{company_id:"river_bakery"}});
assert.equal(actions.handleEconomyClick(target("job-accept","river_bakery")),true);
assert.deepEqual(sent.pop(),{name:"accept_job",params:{company_id:"river_bakery"}});
const companyNode={
  dataset:{econCompany:"river_bakery"},
  querySelector:()=>({value:"meal"})
};
assert.equal(actions.handleEconomyClick({
  dataset:{econ:"company-product",company:"river_bakery"},
  closest:()=>companyNode
}),true);
assert.deepEqual(sent.pop(),{
  name:"company_set_product",params:{company_id:"river_bakery",product:"meal"}
});
assert.equal(actions.handleEconomyClick(target("unhandled","river_bakery")),false);
assert.equal(actions.handleEconomyClick(target("company-owner-shift","river_bakery")),true);
assert.deepEqual(sent.pop(),{name:"company_owner_shift",params:{company_id:"river_bakery"}});
section = "production";
state.economy.owned[0].service = true;
state.economy.owned[0].training_price = 12;
state.economy.owned[0].bookings = 1;
assert.match(views.renderCompanies(), /Horse training uses grain and vegetables/);
assert.match(views.renderCompanies(), /stable-price/);
assert.match(views.renderCompanies(), /company-owner-shift/);
state.economy.jobs[0].industry_xp=15;
state.economy.jobs[0].role_xp=6;
state.economy.jobs[0].shift_reason="No eligible horse training booking";
state.economy.career_experience=[{industry:"horse_trainer",role:"Groom",xp:6}];
assert.match(views.renderEmployment(), /Industry XP 15\/100/);
assert.match(views.renderEmployment(), /No eligible horse training booking/);
assert.match(views.renderEmployment(), /Role experience/);
console.log("Economy views and delegated action handling passed");
