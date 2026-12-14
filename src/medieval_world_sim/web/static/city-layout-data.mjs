/* Authored geographic layouts. Edit in tools/city-map-builder.html, then install
 * the exported JSON using tools/install-city-layout.mjs. */
const crownreach = {
  id:"crownreach", name:"Crownreach", subtitle:"", seed:2715,
  camera:{angle:12,elevation:45,scale:1.09,origin:[155,-4],view:[60,97.5,1140,652.5]},
  palette:{sea:"#779391",shallow:"#a0aea0",land:"#c2b78a",grass:"#8b9067",road:"#d9c49d",
    stone:"#b6a487",ink:"#554b3c",roof:["#a56b4e","#89614c","#926e53","#687774","#b08055","#796751"],
    thatch:["#b49159","#a58a55","#b39a65","#9c8555","#c0a16b"],
    clay:["#a0644c","#a97152","#935d47","#b17d5c"],slate:["#697572","#6e7777","#77796c","#5e686b"]},
  geography:{hex:[15,27],ocean:["west","northwest"],roadApproaches:["northeast","east"]},
  land:[[-220,1550],[210,1550],[280,1050],[244,890],[227,854],[211,824],[196,775],[184,728],[190,670],[202,611],[205,574],[213,535],
    [231,505],[250,477],[241,454],[242,430],[255,402],[278,365],[310,330],[335,312],[365,277],[392,250],[433,210],[477,191],[526,153],[575,130],[615,97],[646,38],
    [702,-320],[1500,-320],[1500,1550]],
  hills:[{id:"crown-hill", x:639,y:329,r:205,height:48}],
  roads:[
    {id:"north-highroad",width:25,points:[[1110,-130],[1000,42],[927,148],[851,237],[788,304],[733,392],[643,471],[570,530]]},
    {id:"east-highroad",width:28,points:[[1410,542],[1160,547],[1016,523],[915,541],[805,527],[698,516],[570,530]]},
    {id:"harbor-road",width:23,points:[[260,474],[336,478],[393,482],[449,503],[570,530]]},
    {id:"south-market-street",width:19,points:[[570,530],[569,601],[585,652],[606,756]]},
    {id:"south-arc",width:16,points:[[303,590],[363,613],[437,639],[585,652],[682,656],[753,646],[858,606],[899,560]]},
    {id:"cathedral-lane",width:15,points:[[405,330],[413,385],[438,442],[449,503],[427,568],[437,639]]},
    {id:"college-lane",width:16,points:[[643,471],[690,443],[733,392],[804,415],[853,467],[805,527]]},
    {id:"cathedral-entrance",width:17,points:[[513,399],[533,402],[549,403]]},
    {id:"market-entrance",width:10,points:[[569,576],[581,575]]},
    {id:"crown-street",width:17,points:[[449,503],[513,455],[549,403],[581,355],[643,350],[700,350],[733,392]]},
    {id:"south-lanes",width:12,points:[[363,613],[382,684],[457,735],[529,720],[606,756],[701,746],[753,646]]},
    {id:"citadel-side-lane",width:10,points:[[581,355],[600,389],[622,419],[643,423],[690,443]]},
    {id:"riverside-lane",width:12,points:[[336,478],[319,526],[303,590],[333,653],[379,701]]},
    {id:"track-road",width:16,points:[[915,541],[958,602],[984,650],[1055,647],[1100,673],[1150,758],[1190,826]]},
    {id:"arena-entrance",width:10,points:[[1100,673],[1084,685],[1070,690]]},
  ],
  // Wall breaks are explicit gates, not roads drawn through intact walls.
  walls:[
    {id:"north-curtain",height:26,width:13,points:[[279,456],[310,388],[360,332],[420,286],[522,250],[643,249],[730,270],[773,292]]},
    {id:"east-curtain",height:26,width:13,points:[[804,322],[861,379],[899,445],[920,520]]},
    {id:"south-curtain",height:26,width:13,points:[[920,562],[910,635],[858,706],[772,764],[677,798],[577,806],[468,785],[370,746],[298,687],[258,621],[253,546],[266,496]]},
  ],
  gates:[
    {id:"northeast-gate",x:788,y:305,angle:49,name:"High Gate"},
    {id:"east-gate",x:919,y:541,angle:90,name:"Merchant Gate"},
    {id:"water-gate",x:272,y:476,angle:100,name:"Water Gate"},
  ],
  landmarks:[
    {id:"royal-citadel",service:"cityhall",kind:"castle",material:"stone",roofMaterial:"slate",x:640,y:315,w:118,d:88,h:49,angle:12,roof:"#647071",name:"Royal Citadel",pin:[0,-10]},
    {id:"cathedral",service:"church",kind:"cathedral",material:"stone",roofMaterial:"slate",x:485,y:373,w:77,d:37,h:57,angle:42,roof:"#677c79",name:"Cathedral",pin:[-33,-8]},
    {id:"university",service:"training",kind:"academy",material:"stone",roofMaterial:"slate",x:798,y:373,w:52,d:43,h:29,angle:30,roof:"#777c65",name:"University",pin:[-29,-12]},
    {id:"market-square",service:"market",kind:"market",x:622,y:575,w:83,d:66,h:13,angle:8,name:"Market Square",pin:[-33,1]},
    {id:"bounty-board",service:"bounties",kind:"board",x:504,y:481,w:24,d:21,h:14,angle:45,name:"Bounty Board",pin:[-6,-2]},
    {id:"merchant-hall",service:"companies",kind:"hall",material:"stone",roofMaterial:"clay",x:365,y:431,w:58,d:38,h:31,angle:12,roof:"#a06e4c",name:"Merchant Hall"},
    {id:"wayfarer-tavern",service:"tavern",kind:"tavern",material:"timber",roofMaterial:"clay",x:475,y:572,w:48,d:30,h:29,angle:26,roof:"#8f5039",name:"Wayfarer's Tavern"},
    {id:"guild-workshops",service:"job",kind:"workshop",material:"timber",roofMaterial:"thatch",x:350,y:550,w:50,d:35,h:22,angle:-12,roof:"#b39a65",name:"Guild Workshops"},
    {id:"armory",service:"armory",kind:"forge",material:"stone",roofMaterial:"slate",x:724,y:572,w:52,d:31,h:24,angle:8,roof:"#6b7774",name:"Armory"},
    {id:"stables-building",service:"stables",kind:"stable",material:"timber",roofMaterial:"clay",x:833,y:622,w:66,d:45,h:25,angle:-27,roof:"#85634e",name:"Stables"},
    {id:"training-yard",service:"training-yard",kind:"yard",x:728,y:713,w:87,d:60,h:11,angle:-14,name:"Training Yard"},
    {id:"caravan-court",service:"caravan-contracts",kind:"stable",material:"timber",roofMaterial:"thatch",x:857,y:499,w:63,d:39,h:20,angle:34,roof:"#a58a55",name:"Caravan Court"},
    {id:"track",service:"track",kind:"amphitheater",x:1015,y:705,w:144,d:88,h:11,angle:-17,name:"Crownreach Amphitheater",pin:[38,-27]},
    {id:"harbor",service:"harbor",kind:"harbor",x:269,y:418,w:24,d:47,h:14,angle:22,name:"Royal Harbor",pin:[-20,-5]},
  ],
  districts:[
    {id:"cathedral-quarter",polygon:[[373,341],[425,295],[563,270],[597,302],[577,440],[466,484],[414,414],[340,410]],count:55,min:10,max:21},
    {id:"east-quarter",polygon:[[693,298],[793,339],[860,400],[896,502],[811,513],[741,488],[682,438]],count:55,min:10,max:21},
    {id:"merchant-quarter",polygon:[[310,421],[421,413],[489,486],[458,564],[404,602],[313,565],[285,510]],count:60,min:10,max:20},
    {id:"old-town",polygon:[[285,599],[360,571],[493,548],[554,555],[565,651],[601,754],[501,776],[383,729],[308,671]],count:115,min:10,max:21},
    {id:"east-town",polygon:[[611,489],[756,460],[903,548],[860,668],[771,733],[674,768],[603,730],[580,620]],count:115,min:10,max:21},
    {id:"crown-hill-homes",polygon:[[523,390],[577,363],[642,357],[708,378],[693,443],[646,473],[577,482],[536,452]],count:45,min:11,max:21},
    {id:"market-side",polygon:[[470,511],[519,490],[566,478],[615,483],[641,522],[633,575],[590,603],[514,600]],count:35,min:10,max:20},
    {id:"south-terraces",polygon:[[389,682],[468,653],[576,668],[642,718],[664,783],[564,791],[473,768],[392,731]],count:50,min:10,max:19},
  ],
  scenery:[
    {id:"northern-wood",kind:"forest",polygon:[[711,-100],[1120,-50],[1200,220],[978,264],[876,184],[745,166]],count:90},
    {id:"eastern-wood",kind:"forest",polygon:[[1082,275],[1350,232],[1350,490],[1108,470],[1022,410]],count:70},
    {id:"crown-gardens",kind:"forest",polygon:[[542,363],[581,359],[591,388],[560,418],[536,405]],count:7},
    {id:"east-green",kind:"forest",polygon:[[665,574],[697,580],[698,627],[675,630]],count:7},
    {id:"cathedral-close",kind:"garden",polygon:[[449,393],[476,401],[493,423],[463,437],[444,422]],count:4},
    {id:"market-green",kind:"garden",polygon:[[610,618],[652,615],[665,643],[618,644]],count:4},
    {id:"west-green",kind:"garden",polygon:[[398,668],[433,666],[446,691],[417,705],[396,690]],count:4},
    {id:"hill-grove",kind:"garden",polygon:[[590,432],[614,444],[623,468],[605,482],[579,460]],count:4},
    {id:"south-wood",kind:"forest",polygon:[[301,850],[449,855],[540,1090],[760,1270],[209,1300]],count:66},
    {id:"outer-fields",kind:"fields",polygon:[[820,798],[938,761],[1146,823],[1205,1010],[940,1040],[776,937]],count:7},
  ],
  extras:[
    {id:"west-dock",kind:"pier",x:204,y:466,w:106,d:15,h:6,angle:9},
    {id:"north-dock",kind:"pier",x:235,y:385,w:82,d:15,h:6,angle:14},
    {id:"south-dock",kind:"pier",x:192,y:540,w:84,d:14,h:6,angle:5},
    {id:"ship-one",kind:"ship",x:132,y:410,w:66,d:18,h:42,angle:75,rig:"square"},
    {id:"ship-two",kind:"ship",x:207,y:327,w:58,d:17,h:38,angle:55,rig:"square"},
    {id:"ship-three",kind:"ship",x:120,y:560,w:54,d:15,h:33,angle:-25,rig:"lateen"},
    {id:"ship-four",kind:"ship",x:75,y:306,w:56,d:15,h:34,angle:36,rig:"square"},
    {id:"harbor-watch",kind:"tower",x:264,y:373,w:21,d:21,h:35,angle:0,roof:"#777c65"},
    {id:"north-chapel",kind:"house",x:559,y:297,w:20,d:18,h:19,angle:15,roof:"#6e7d76"},
    {id:"watch-house",kind:"house",x:315,y:609,w:24,d:19,h:22,angle:34,roof:"#8f6550"},
    {id:"gallows-field",kind:"house",x:987,y:444,w:27,d:19,h:17,angle:12,roof:"#956c4f"},
    {id:"road-inn",kind:"house",x:962,y:372,w:34,d:23,h:21,angle:43,roof:"#a86e51"},
  ],
  labels:[
    {id:"western-sea",text:"WESTERN SEA",x:340,y:135,kind:"water"},
    {id:"old-quarter",text:"OLD TOWN",x:455,y:711,kind:"district"},
    {id:"crown-hill",text:"CROWN HILL",x:610,y:227,kind:"district"},
  ]
};


/* The regional atlas is hand-planned in world space. Each city has its own
 * perimeter, street graph, civic sites, geographical orientation and seed.
 * Only reusable architectural dimensions, material swatches and the gate
 * junction compiler are shared. Local roads within a hex are interpretive. */
const basePalette=crownreach.palette;
const palettes={
  forest:{land:"#b4b38a",grass:"#85926a",road:"#d3c19a"},
  wetland:{land:"#aeb498",grass:"#778c76",road:"#c8bea0",sea:"#779b9a",shallow:"#a3b4a4"},
  steppe:{land:"#c6ba8c",grass:"#9f9d72",road:"#d9c6a3"},
  grassland:{land:"#b7b482",grass:"#8c985c",road:"#d7c49d"},
  desert:{land:"#d2ba8f",grass:"#b2a077",road:"#e2c9a0",stone:"#bca181",sea:"#7f9c9b",shallow:"#afbcaa",
    roof:["#b98c62","#a57d56","#b99e79"],clay:["#a77b55","#b78b61","#b99974"],thatch:["#b6a174","#b6a279","#baa779"]},
};
const rect=(a,b,c,d)=>[[a,b],[c,b],[c,d],[a,d]];
const inland=rect(-500,-500,1700,1600);
const westCoast=[[-400,1600],[235,1600],[236,970],[209,843],[190,773],[204,695],[181,632],[216,532],[203,465],[229,388],[205,318],[230,235],[221,155],[273,65],[294,-300],[1800,-300],[1800,1600]];
const nwCoast=[[-400,1600],[110,1600],[130,920],[177,805],[203,710],[181,610],[206,540],[247,466],[262,376],[320,330],[359,253],[442,205],[497,113],[570,12],[650,-300],[1800,-300],[1800,1600]];
const swCoast=[[-400,-300],[1800,-300],[1800,1600],[1100,1600],[1010,1110],[930,1010],[830,980],[716,877],[617,857],[551,817],[458,786],[377,735],[325,685],[265,580],[210,510],[165,433],[126,304],[-400,290]];
const direction={east:[1,0],west:[-1,0],northeast:[.62,-.78],northwest:[-.62,-.78],southeast:[.62,.78],southwest:[-.62,.78]};
const road=(id,width,points)=>({id,width,points});
const hill=(id,x,y,r,height)=>({id,x,y,r,height});
const field=(id,polygon,count=6)=>({id,kind:"fields",polygon,count});
const grove=(id,polygon,count=45)=>({id,kind:"forest",polygon,count});
const garden=(id,polygon,count=5)=>({id,kind:"garden",polygon,count});
const district=(id,polygon,count,min=13,max=22)=>({id,polygon,count,min,max});
const label=(id,text,x,y,kind="district")=>({id,text,x,y,kind});
const extra=(id,kind,x,y,w,d,h,angle=0,more={})=>({id,kind,x,y,w,d,h,angle,...more});
const river=(id,width,points)=>({id,width,points});
const bridge=(id,x,y,w,angle=90)=>extra(id,"bridge",x,y,w,22,17,angle);
const mountain=(id,x,y,w,d,h,angle=0)=>extra(id,"mountain",x,y,w,d,h,angle);
const civic={
  cityhall:["hall",67,42,33],church:["cathedral",69,33,45],training:["academy",65,49,25],
  market:["market",74,59,12],bounties:["board",22,20,14],tavern:["tavern",47,31,27],
  job:["workshop",46,32,23],armory:["forge",44,28,24],companies:["hall",38,24,24],stables:["stable",68,42,24],"training-yard":["yard",76,49,11],
  "caravan-contracts":["stable",60,38,20],track:["amphitheater",107,69,11],
  gathering:["garden",42,32,9],investigation:["board",22,20,14],
};
function landmarks(lots){
  return lots.map(([service,x,y,angle=0,overrides={}])=>{
    const [kind,w,d,h]=civic[service];
    return {id:service,service,kind,x,y,w,d,h,angle,...overrides};
  });
}
function fortify(ring,entrances,height=25){
  // Entry specifications name the precise edge and exit direction. Cut a
  // 40-unit gate opening, then let the same road pass through its midpoint.
  const gates=[],roads=[],gaps=[];
  for(const [edge,t,dir,name,inside,width=23,localEnd=null] of entrances){
    const a=ring[edge],b=ring[(edge+1)%ring.length],dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);
    const pos=[a[0]+dx*t,a[1]+dy*t],u=[dx/len,dy/len],v=direction[dir];
    const id=(localEnd?"water":dir)+"-gate";
    gates.push({id,x:pos[0],y:pos[1],angle:Math.atan2(dy,dx)*180/Math.PI,name});
    gaps.push({edge,t,before:[pos[0]-21*u[0],pos[1]-21*u[1]],after:[pos[0]+21*u[0],pos[1]+21*u[1]]});
    roads.push(road(localEnd?"shore-access":dir+"-approach",width,localEnd?[localEnd,pos,...inside]:[[pos[0]+v[0]*470,pos[1]+v[1]*470],[pos[0]+v[0]*100,pos[1]+v[1]*100],pos,...inside]));
  }
  gaps.sort((a,b)=>a.edge-b.edge||a.t-b.t);
  const walls=gaps.map((g,i)=>{
    const next=gaps[(i+1)%gaps.length],points=[g.after];
    let e=g.edge;
    do{e=(e+1)%ring.length;points.push(ring[e]);}while(e!==next.edge);
    points.push(next.before);
    return {id:"curtain-"+i,height,width:13,points};
  });
  return {gates,roads,walls};
}
// World-route crossings get a physical bridge rather than a road that
// disappears at one bank and magically resumes on the other.
function approachBridges(roads,rivers){
  const bridges=[];
  for(const r of roads.filter(r=>r.id.endsWith("-approach")))for(const river of rivers)
    for(let i=1;i<r.points.length;i++)for(let j=1;j<river.points.length;j++){
      const [a,b]=[r.points[i-1],r.points[i]], [c,d]=[river.points[j-1],river.points[j]];
      const u=[b[0]-a[0],b[1]-a[1]],v=[d[0]-c[0],d[1]-c[1]],q=[c[0]-a[0],c[1]-a[1]];
      const cross=(a,b)=>a[0]*b[1]-a[1]*b[0],den=cross(u,v);
      if(Math.abs(den)<.01)continue;
      const t=cross(q,v)/den,k=cross(q,u)/den;
      if(t<0||t>1||k<0||k>1)continue;
      const x=a[0]+u[0]*t,y=a[1]+u[1]*t,sin=Math.abs(den)/(Math.hypot(...u)*Math.hypot(...v));
      if(bridges.some(b=>Math.hypot(x-b.x,y-b.y)<river.width))continue;
      bridges.push(bridge("route-bridge-"+bridges.length,x,y,Math.min(190,river.width/Math.max(.35,sin)+22),Math.atan2(u[1],u[0])*180/Math.PI));
    }
  return bridges;
}
function plan({id,name,hex,biome,seed,ring,entries,roads=[],lots=[],districts=[],scenery=[],extras=[],labels=[],hills=[],rivers=[],coast=[],mountains=[],land=inland,view=[70,55,1080,640],origin=[42,55],angle=0,height=25,urban,kind="city",walls,gates}){
  const f=ring&&entries?.length?fortify(ring,entries,height):{roads:[],walls:[],gates:[]};
  return {id,name,subtitle:"",seed,kind,camera:{angle,elevation:45,scale:1.03,origin,view},
    palette:{...basePalette,...palettes[biome]},geography:{hex,biome,ocean:coast,mountains,roadApproaches:id==="settlement-01"?["southwest"]:(entries||[]).filter(e=>!e[6]).map(e=>e[2])},
    land,hills,roads:[...f.roads,...roads],walls:walls||f.walls,gates:gates||f.gates,landmarks:landmarks(lots).map(b=>b.service==="track"&&["settlement-02","settlement-03","settlement-05","settlement-08","settlement-09","settlement-10"].includes(id)?{...b,kind:"track",w:Math.min(b.w,90),d:Math.min(b.d,56)}:b),
    districts,scenery,extras:[...extras,...(id==="settlement-01"?[]:approachBridges(f.roads,rivers))],labels,rivers,urban:urban||(ring?[ring]:[])};
}
// Mistridge: the one settlement actually on a river tile. Long, low banks
// developed independently around three bridgeheads. The only world road
// arrives from the southwest; north-bank lanes are strictly local.
const mistridge=plan({
  id:"settlement-01",name:"Mistridge",hex:[35,3],biome:"wetland",seed:11291,angle:-16,origin:[-90,160],view:[55,55,1085,640],
  rivers:[river("mistridge-river",82,[[-350,480],[160,464],[320,447],[535,465],[730,453],[970,465],[1400,438]])],
  urban:[[[272,422],[255,290],[338,190],[536,169],[735,193],[851,277],[862,414]],[[258,506],[845,507],[822,635],[746,731],[512,787],[343,722],[250,620]]],
  roads:[
    road("southwest-approach",24,[[-100,1040],[134,801],[269,667],[350,599],[496,577]]),
    road("north-quay",19,[[275,385],[400,383],[535,409],[700,394],[831,385]]),
    road("south-quay",19,[[270,526],[402,530],[535,533],[700,520],[827,526]]),
    road("three-bridges-west",21,[[400,256],[400,383],[400,530],[389,669]]),
    road("three-bridges-centre",22,[[535,249],[535,409],[535,533],[535,724]]),
    road("three-bridges-east",21,[[700,260],[700,394],[700,520],[701,660]]),
    road("north-crescent",15,[[285,332],[400,256],[535,249],[700,260],[819,327]]),
    road("south-crescent",16,[[285,611],[389,669],[535,724],[701,660],[803,592]]),
    road("south-market-lane",17,[[350,599],[496,577],[608,590],[803,592]]),
    road("arena-footway",13,[[389,669],[430,755],[458,784],[470,790]])
  ],
  walls:[{id:"north-rampart",height:22,width:12,points:[[267,397],[255,291],[338,190],[536,169],[735,193],[851,277],[862,402]]},
    {id:"south-west-rampart",height:23,width:12,points:[[258,517],[247,612],[254,650]]},
    {id:"southwest-rampart",height:23,width:12,points:[[284,684],[343,722],[410,747]]},
    {id:"south-rampart",height:23,width:12,points:[[450,763],[512,787],[746,731],[822,635],[845,520]]}],
  gates:[{id:"southwest-gate",x:269,y:667,angle:48,name:"Fen Gate"},{id:"arena-gate",x:430,y:755,angle:21.8,name:"Arena Gate"}],
  lots:[["cityhall",469,309,-8,{kind:"castle",w:70,d:53,h:38}],["church",623,220,15],["training",648,323,-15,{w:47,d:36}],
    ["market",605,635,0],["bounties",574,555,0],["tavern",468,620,8],["job",340,332,-25],["armory",340,257,0,{material:"stone",roofMaterial:"slate"}],["companies",500,665,0,{material:"stone",roofMaterial:"clay"}],
    ["stables",762,563,0,{w:48,d:32}],["training-yard",719,688,-20,{w:53,d:35}],["caravan-contracts",302,571,12],["track",479,840,-5]],
  districts:[district("north-old-town",[[285,395],[289,294],[345,218],[520,203],[819,265],[840,410]],125,12,20),
    district("south-bank",[[278,545],[820,545],[800,634],[735,710],[505,756],[350,698],[276,617]],145,12,21)],
  scenery:[grove("fen-willows",rect(70,135,235,400),50),grove("eastern-willows",rect(905,500,1135,760),52),field("south-fields",rect(540,827,740,965),7),
    garden("north-green",rect(554,275,596,343),5),garden("south-green",rect(640,549,680,598),4)],
  extras:[bridge("willow-bridge",400,453,100),bridge("bell-bridge",535,465,102),bridge("stone-bridge",700,455,104)],
  labels:[label("river-label","MISTRIDGE RIVER",180,465,"water"),label("downstream","LOW FENS",950,570)]
});
const elderbrook=plan({
  id:"settlement-02",name:"Elderbrook",hex:[7,5],biome:"forest",seed:21433,coast:["northwest","west"],land:nwCoast,angle:-3,view:[115,60,1030,625],
  ring:[[383,370],[470,289],[610,227],[761,237],[876,316],[933,438],[930,620],[826,745],[654,787],[493,720],[372,588]],
  entries:[[6,.6,"southeast","Forest Gate",[[815,634],[706,564],[604,493]]],[10,.78,"west","Fisher Gate",[[451,421]],13,[331,398]]],
  roads:[road("harbor-highstreet",23,[[451,421],[604,493],[706,564]]),road("hill-lane",16,[[484,332],[535,390],[604,493],[576,627],[654,745]]),road("shore-crescent",16,[[404,535],[484,592],[576,627],[708,668],[842,634],[909,528]]),road("upper-lane",16,[[535,390],[643,326],[761,302],[849,365],[889,465],[706,564]]),road("market-lane",15,[[484,592],[530,524],[604,493],[718,460],[849,365]])],
  lots:[["cityhall",699,365,-10,{kind:"castle",w:75,d:59,h:40}],["church",576,317,-16],["training",830,432,30,{w:48,d:35}],["market",641,590,10],["bounties",560,580,0],["tavern",493,477,20],["job",446,519,8],["armory",436,459,0,{material:"stone",roofMaterial:"slate"}],["companies",551,660,0,{material:"stone",roofMaterial:"clay"}],["stables",759,493,-20],["training-yard",812,560,-12],["caravan-contracts",807,699,-40],["track",710,708,8]],
  districts:[district("upper-ward",[[417,372],[482,314],[605,255],[747,258],[868,331],[911,475],[719,469],[600,449]],115),district("shore-ward",[[391,434],[603,502],[702,579],[901,510],[907,607],[809,723],[650,757],[491,698],[392,580]],150)],
  hills:[hill("brook-hill",700,327,170,30)],scenery:[grove("east-forest",rect(967,195,1200,604),85),grove("south-forest",rect(350,804,780,1050),65),garden("chapel-green",rect(520,290,553,337)),field("south-fields",rect(850,800,1140,1000))],
  extras:[extra("fishing-pier","pier",295,388,91,15,5,-37),extra("fishing-sail","ship",232,351,47,14,30,42,{rig:"lateen"}),extra("fishing-cog","ship",320,234,52,15,34,15,{rig:"square"})],
  labels:[label("sea","WESTERN SEA",176,252,"water")]
});
const ashfall=plan({
  id:"settlement-03",name:"Ashfall",hex:[69,7],biome:"steppe",seed:32691,angle:4,
  ring:[[302,320],[396,242],[559,209],[722,242],[834,329],[876,473],[800,617],[638,691],[460,660],[315,563],[270,438]],
  entries:[[9,.64,"southwest","Steppe Gate",[[384,542],[506,487],[604,440]]]],
  roads:[road("ridge-lane",19,[[323,371],[456,337],[604,440],[763,357],[841,420]]),road("market-way",19,[[399,280],[456,337],[506,487],[460,614]]),road("south-loop",17,[[348,513],[506,487],[628,557],[774,548],[823,477]]),road("keep-lane",15,[[559,255],[604,440],[628,557],[638,650]]),road("east-lane",15,[[704,291],[763,357],[774,548]])],
  lots:[["cityhall",637,305,4,{kind:"castle",w:89,d:61,h:42}],["church",522,319,-30],["training",718,443,15],["market",542,569,9],["bounties",589,491,0],["tavern",425,460,30],["job",360,420,0],["armory",420,385,0,{material:"stone",roofMaterial:"slate"}],["companies",597,634,0,{material:"stone",roofMaterial:"clay"}],["stables",667,514,-8],["training-yard",698,601,-6],["caravan-contracts",421,583,25],["track",939,594,30]],
  hills:[hill("ash-ridge",575,284,195,47)],districts:[district("upper-ridge",[[309,348],[404,265],[557,232],[717,263],[815,339],[854,469],[600,445]],105),district("lower-ward",[[289,443],[603,450],[849,489],[785,604],[638,667],[459,640],[333,548]],90)],
  scenery:[field("western-grain",rect(55,225,260,620),10),field("southern-grain",rect(412,730,775,940),9),grove("ridge-copse",rect(805,132,1040,293),24),garden("market-green",rect(543,580,593,615),4)],
  rivers:[river("southern-brook",29,[[-300,885],[70,864],[330,923],[610,866],[880,819],[1190,838],[1500,792]])],
  labels:[label("steppe","ASHEN STEPPE",1004,350)]
});
const elderhaven=plan({
  id:"settlement-04",name:"Elderhaven",hex:[23,9],biome:"forest",seed:43761,land:westCoast,coast:["west"],angle:3,view:[25,50,1120,650],
  ring:[[300,261],[437,208],[619,216],[766,275],[864,372],[914,520],[852,659],[714,749],[543,763],[377,700],[292,576],[273,415]],
  entries:[[2,.58,"northeast","Highwood Gate",[[690,327],[611,433]]],[4,.62,"east","East Gate",[[763,457],[611,433]]],[6,.46,"southeast","Caravan Gate",[[765,616],[611,552],[611,433]]],[10,.70,"west","Harbor Gate",[[395,421]],14,[215,416]]],
  roads:[road("coast-lane",21,[[395,421],[482,465],[611,433]]),road("north-square",17,[[437,252],[482,342],[611,433],[611,552],[543,718]]),road("west-quay-lane",15,[[325,329],[395,421],[368,542],[431,637],[543,718]]),road("south-arc",16,[[368,542],[480,553],[611,552],[765,616]]),road("east-arc",15,[[690,327],[763,457],[765,616]])],
  lots:[["cityhall",570,316,-10,{kind:"castle",w:83,d:59,h:38}],["church",430,351,17],["training",760,357,38],["market",555,496,-8],["bounties",646,484,0],["tavern",440,501,22],["job",335,481,0],["armory",335,541,0,{material:"stone",roofMaterial:"slate"}],["companies",510,416,0,{material:"stone",roofMaterial:"clay"}],["stables",812,534,0],["training-yard",671,643,-10],["caravan-contracts",815,609,-28],["track",508,604,0]],
  districts:[district("harbor-ward",[[313,283],[437,231],[616,240],[690,310],[615,433],[482,465],[313,432]],145,12,20),district("lower-ward",[[315,447],[482,465],[610,456],[845,476],[884,522],[834,642],[710,727],[548,740],[391,676],[315,576]],180,12,21)],
  hills:[hill("elder-hill",561,287,180,30)],scenery:[grove("highwood",rect(859,105,1200,289),75),grove("southeast-wood",rect(938,600,1250,900),70),garden("church-close",rect(393,320,414,366),4),field("south-farms",rect(413,800,779,1010),10)],
  extras:[extra("coastal-wharf","pier",174,416,96,15,5,5),extra("merchant-boat","ship",123,348,60,16,35,-22),extra("fishing-boat","ship",105,541,44,14,30,18,{rig:"lateen"})],
  labels:[label("sea","WESTERN SEA",113,660,"water")]
});
const dustfall=plan({
  id:"settlement-05",name:"Dustfall",hex:[61,23],biome:"desert",seed:54281,angle:-4,height:22,
  ring:[[359,244],[595,210],[789,277],[892,412],[857,610],[727,720],[478,715],[319,594],[276,406]],
  entries:[[8,.48,"northwest","Sand Gate",[[412,344],[543,440]]],[4,.57,"southeast","River Gate",[[719,588],[611,510],[543,440]]]],
  roads:[road("caravan-street",24,[[412,344],[543,440],[611,510],[719,588]]),road("north-bazaar",17,[[462,264],[543,440],[679,340],[808,381],[846,478]]),road("lower-lanes",16,[[311,463],[420,488],[611,510],[808,516],[846,478]]),road("south-lane",15,[[420,488],[432,612],[595,653],[719,588],[805,611]]),road("east-lane",14,[[679,340],[672,441],[719,588]])],
  lots:[["cityhall",606,289,10,{kind:"castle",w:77,d:54,h:35}],["church",447,437,-25],["training",758,432,-4],["market",567,348,20],["bounties",608,550,0],["tavern",460,526,0],["job",366,410,10],["armory",396,305,0,{material:"stone",roofMaterial:"slate"}],["companies",522,278,0,{material:"stone",roofMaterial:"clay"}],["stables",775,549,0],["training-yard",685,659,-8],["caravan-contracts",361,535,20],["track",531,581,4]],
  hills:[hill("sand-ridge",280,220,190,25),hill("south-dune",979,770,180,22)],
  rivers:[river("eastern-watercourse",40,[[1120,-300],[1032,140],[1012,330],[970,490],[1007,659],[1114,910]])],
  districts:[district("north-bazaar",[[339,289],[595,234],[776,297],[866,413],[842,460],[590,438],[310,415]],85,15,24),district("southern-courts",[[310,444],[858,481],[837,598],[720,698],[487,693],[339,578]],95,15,24)],
  scenery:[field("irrigated-east",rect(914,300,961,600),7),field("river-farms",rect(1059,330,1190,600),8),garden("oasis-court",rect(635,355,664,398),5),grove("river-grove",rect(1059,660,1175,835),23)],
  labels:[label("sand","DUSTFALL BASIN",172,695)]
});
const goldenhaven=plan({
  id:"settlement-06",name:"Goldenhaven",hex:[29,29],biome:"grassland",seed:65371,angle:2,mountains:["east"],view:[65,65,1120,620],
  ring:[[295,291],[425,224],[617,208],[792,265],[858,365],[878,528],[802,653],[650,714],[474,716],[328,649],[252,502],[251,377]],
  entries:[[0,.5,"northwest","Highroad Gate",[[429,338],[537,448]]],[4,.53,"east","Mountain Gate",[[757,452],[537,448]]],[9,.47,"southwest","Meadow Gate",[[394,570],[537,448]]],[11,.50,"west","West Gate",[[357,422],[537,448]]]],
  roads:[road("market-axis",20,[[451,268],[429,338],[537,448],[626,543],[650,674]]),road("southern-crescent",17,[[300,519],[394,570],[506,610],[626,543],[747,569],[828,518]]),road("north-lane",16,[[429,338],[548,316],[653,338],[757,452]]),road("church-lane",16,[[357,422],[394,570],[506,610]]),road("east-loop",16,[[653,338],[706,417],[747,569]])],
  lots:[["cityhall",601,268,10,{kind:"castle",w:85,d:62,h:43}],["church",418,397,12],["training",719,344,30],["market",592,403,4],["bounties",557,516,0],["tavern",444,469,10],["job",329,479,-8],["armory",354,364,0,{material:"stone",roofMaterial:"slate"}],["companies",517,368,0,{material:"stone",roofMaterial:"clay"}],["stables",780,406,16],["training-yard",701,620,-12],["caravan-contracts",377,619,24],["track",555,662,0]],
  hills:[hill("golden-rise",586,280,190,31)],
  districts:[district("high-ward",[[277,298],[430,249],[615,232],[775,283],[850,370],[850,459],[538,421],[277,378]],135,12,21),district("meadow-ward",[[276,437],[538,467],[848,482],[789,633],[648,692],[476,692],[343,630],[277,505]],145,12,21)],
  scenery:[field("north-meadows",rect(55,95,252,290),11),field("south-meadows",rect(362,756,760,945),13),grove("mountain-wood",rect(918,400,1120,680),38),garden("university-green",rect(658,287,707,319),5)],
  extras:[mountain("east-peak-a",1090,172,300,290,157,22),mountain("east-peak-b",1210,245,320,315,182,5),mountain("east-peak-c",1010,280,230,220,105,-18)],
  labels:[label("mountains","EASTERN FOOTHILLS",1030,382)]
});
const ashwatch=plan({
  id:"settlement-07",name:"Ashwatch",hex:[43,41],biome:"steppe",seed:76441,angle:-2,mountains:["northwest","southwest"],view:[25,45,1135,675],
  ring:[[329,251],[459,190],[633,199],[774,270],[851,389],[863,546],[774,666],[603,719],[425,692],[308,590],[270,433]],
  entries:[[0,.53,"northwest","Watch Gate",[[421,329],[557,430]]],[4,.51,"east","East Gate",[[729,465],[557,430]]]],
  roads:[road("watch-road",21,[[421,329],[557,430],[623,549],[603,674]]),road("upper-terrace",16,[[302,397],[421,329],[564,300],[701,325],[774,420],[729,465]]),road("lower-terrace",17,[[308,502],[424,553],[623,549],[729,465],[821,523]]),road("south-lane",16,[[424,553],[477,641],[603,674],[738,627],[821,523]]),road("east-spur",15,[[701,325],[680,413],[729,465]])],
  lots:[["cityhall",521,253,-8,{kind:"castle",w:91,d:64,h:51}],["church",529,351,13],["training",628,363,10],["market",552,593,0],["bounties",512,443,0],["tavern",442,426,30],["job",361,465,-10],["armory",356,405,0,{material:"stone",roofMaterial:"slate"}],["companies",417,618,0,{material:"stone",roofMaterial:"clay"}],["stables",749,530,12],["training-yard",673,598,0],["caravan-contracts",362,570,12],["track",507,501,-5]],
  hills:[hill("watch-rise",492,267,205,54),hill("rocky-slope",252,446,140,29)],
  rivers:[river("ashwatch-brook",26,[[-240,925],[128,880],[361,831],[641,876],[905,743],[1270,772]])],
  districts:[district("terraced-upper",[[310,282],[460,214],[630,222],[765,286],[826,393],[740,434],[556,414],[290,411]],100,13,22),district("terraced-lower",[[292,450],[556,440],[837,470],[842,545],[763,647],[604,698],[429,665],[330,573]],94,13,22)],
  scenery:[field("east-pasture",rect(919,479,1190,694),9),grove("beech-copse",rect(850,116,1100,285),29),garden("watch-garden",rect(586,329,619,360))],
  extras:[mountain("western-high-peak",142,190,290,310,149,0),mountain("western-shoulder",55,355,280,320,137,-16),mountain("west-slope",50,554,220,290,95,2),mountain("southwest-ridge",98,754,310,290,126,17)],
  labels:[label("western-ridge","WESTERN RANGE",152,497)]
});
const dusthaven=plan({
  id:"settlement-08",name:"Dusthaven",hex:[69,43],biome:"desert",seed:87531,angle:1,height:21,
  ring:[[313,326],[406,258],[574,225],[748,264],[837,358],[873,497],[800,605],[640,677],[464,664],[322,575],[265,452]],
  entries:[[0,.50,"northwest","Oasis Gate",[[417,367],[547,453]]],[10,.47,"west","Caravan Gate",[[391,453],[547,453]]]],
  roads:[road("souq-axis",20,[[417,367],[547,453],[704,466],[818,491]]),road("courtyard-loop",17,[[331,400],[417,367],[562,299],[701,330],[761,398],[704,466],[650,569],[512,597],[401,532],[391,453]]),road("souq-lane",16,[[547,453],[512,597],[464,637]]),road("south-street",15,[[401,532],[512,597],[650,569],[775,562]])],
  lots:[["cityhall",613,365,-4,{kind:"hall",w:67,d:45,h:32}],["church",509,376,14],["training",691,399,-7],["market",601,504,0],["bounties",568,427,0],["tavern",463,486,6],["job",331,483,-12],["armory",396,413,0,{material:"stone",roofMaterial:"slate"}],["companies",490,535,0,{material:"stone",roofMaterial:"clay"}],["stables",796,442,0],["training-yard",740,519,10],["caravan-contracts",363,545,32],["track",609,625,0,{w:89,d:53}]],
  hills:[hill("dune-a",992,263,180,31),hill("dune-b",1040,654,235,24)],
  rivers:[river("northern-oasis-stream",34,[[-320,153],[104,179],[346,139],[605,160],[843,137],[1094,188],[1440,109]])],
  districts:[district("north-courts",[[315,350],[407,284],[574,248],[741,287],[815,367],[843,470],[550,440],[291,449]],80,15,25),district("south-courts",[[293,468],[550,461],[844,493],[787,583],[641,653],[470,642],[339,566]],90,15,24)],
  scenery:[field("oasis-plots",rect(573,38,932,123),8),grove("river-trees",rect(765,184,1120,253),21),garden("courtyard",rect(632,402,669,436),4),field("date-plots",rect(875,293,986,480),6)],
  labels:[label("dunes","THE DRY EXPANSE",980,525)]
});
const elderridge=plan({
  id:"settlement-09",name:"Elderridge",hex:[21,45],biome:"forest",seed:98613,coast:["southwest","south"],land:swCoast,angle:-3,view:[85,55,1065,650],
  ring:[[341,282],[470,210],[650,214],[799,286],[866,405],[918,558],[826,694],[663,747],[504,692],[378,605],[307,452]],
  entries:[[0,.54,"northwest","Wood Gate",[[446,335],[569,444]]],[2,.53,"northeast","Ridge Gate",[[721,332],[569,444]]],[5,.52,"southeast","South Gate",[[783,601],[695,515],[569,444]]],[9,.23,"southwest","Shore Gate",[[442,528]],13,[347,667]]],
  roads:[road("ridge-way",21,[[446,335],[569,444],[695,515],[783,601]]),road("upper-arc",16,[[351,406],[446,335],[570,300],[721,332],[795,414]]),road("coastal-street",18,[[345,499],[442,528],[569,444],[695,515],[773,450],[858,501]]),road("lower-crescent",16,[[442,528],[512,623],[648,660],[783,601]]),road("church-way",15,[[570,300],[569,444],[512,623]])],
  lots:[["cityhall",693,430,-8,{kind:"castle",w:87,d:60,h:47}],["church",488,430,20],["training",675,285,11],["market",794,526,8],["bounties",582,487,0],["tavern",440,485,-10],["job",380,454,0],["armory",410,404,0,{material:"stone",roofMaterial:"slate"}],["companies",684,686,0,{material:"stone",roofMaterial:"clay"}],["stables",863,547,16,{w:50,d:34}],["training-yard",765,661,-6],["caravan-contracts",709,599,-22],["track",618,582,-12]],
  hills:[hill("elder-ridge",599,315,235,62)],
  districts:[district("ridge-homes",[[346,302],[471,237],[648,239],[785,310],[846,404],[866,466],[568,421],[328,443]],135,12,20),district("coastal-homes",[[332,466],[565,448],[881,544],[812,672],[665,724],[510,670],[394,593]],150,12,21)],
  scenery:[grove("northern-pines",rect(72,82,355,286),82),grove("east-pines",rect(940,240,1210,670),87),garden("high-green",rect(638,268,680,319),6),field("east-fields",rect(900,754,1110,930),8)],
  extras:[extra("shore-jetty","pier",325,687,80,14,5,-38),extra("coast-boat","ship",285,722,51,14,31,14,{rig:"lateen"}),extra("coast-cog","ship",424,814,57,16,35,55,{rig:"square"})],
  labels:[label("sea","WESTERN SEA",228,805,"water")]
});
const ashbrook=plan({
  id:"settlement-10",name:"Ashbrook",hex:[51,55],biome:"steppe",seed:10741,angle:3,mountains:["southwest","south"],view:[35,50,1115,675],
  ring:[[299,313],[421,231],[602,195],[773,253],[859,363],[886,520],[811,644],[660,722],[480,703],[343,626],[271,472]],
  entries:[[0,.49,"northwest","Hill Gate",[[435,346],[567,442]]],[3,.46,"northeast","Eastern Gate",[[747,360],[567,442]]]],
  roads:[road("market-cross",21,[[435,346],[567,442],[687,537],[811,644]]),road("north-ring",16,[[329,390],[435,346],[562,290],[687,296],[747,360]]),road("east-street",17,[[747,360],[780,451],[687,537],[663,682]]),road("brook-lane",17,[[292,499],[416,497],[567,442],[562,589],[480,671]]),road("south-street",16,[[416,497],[451,589],[562,589],[687,537],[817,563]])],
  lots:[["cityhall",621,348,-13,{kind:"castle",w:79,d:57,h:43}],["church",527,362,23],["training",799,377,10,{w:46,d:35}],["market",683,453,0],["bounties",538,480,0],["tavern",473,443,-10],["job",364,450,7],["armory",394,400,0,{material:"stone",roofMaterial:"slate"}],["companies",608,528,0,{material:"stone",roofMaterial:"clay"}],["stables",813,418,4,{w:46,d:30}],["training-yard",722,635,-8,{w:60,d:38}],["caravan-contracts",374,551,12],["track",603,649,-7]],
  hills:[hill("brook-fell",540,270,177,35)],
  rivers:[river("eastern-brook",38,[[1010,-200],[974,151],[1018,330],[982,542],[880,727],[735,879],[636,1120]])],
  districts:[district("upper-brook",[[305,329],[423,257],[603,220],[762,277],[834,378],[857,467],[566,419],[290,453]],104,13,22),district("market-homes",[[293,480],[566,453],[862,508],[797,623],[658,698],[482,678],[359,608]],110,13,22)],
  scenery:[field("east-irrigation",rect(1059,300,1198,615),7),field("north-meadow",rect(54,126,239,315),8),grove("brook-wood",rect(938,610,1160,821),35),garden("chapel-close",rect(519,326,551,370),5)],
  extras:[mountain("southern-peak",219,848,335,315,158,4),mountain("south-shoulder",357,932,300,290,122,0),mountain("west-fell",94,706,275,300,128,0)],
  labels:[label("mountain","SOUTHERN FOOTHILLS",175,600)]
});
const elderfall=plan({
  id:"settlement-11",name:"Elderfall",hex:[25,59],biome:"forest",seed:11853,coast:["southwest","south"],land:swCoast,angle:2,view:[80,50,1070,660],
  ring:[[359,238],[507,185],[676,194],[825,272],[888,398],[872,556],[786,688],[630,738],[474,654],[357,535],[313,385]],
  entries:[[2,.57,"northeast","Great Gate",[[728,343],[589,435]]],[8,.45,"southwest","Fisher Gate",[[511,546]],13,[405,716]]],
  roads:[road("great-street",23,[[728,343],[589,435],[511,546],[476,624]]),road("crescent-road",19,[[336,390],[429,356],[589,435],[681,553],[786,640]]),road("east-shore-road",17,[[728,343],[806,426],[766,508],[681,553],[630,703]]),road("upper-lane",16,[[425,246],[429,356],[536,301],[647,278],[728,343]]),road("market-lane",16,[[375,476],[511,546],[681,553],[833,514]])],
  lots:[["cityhall",598,350,-12,{kind:"castle",w:91,d:58,h:43}],["church",479,414,25],["training",800,358,-8,{w:49,d:34}],["market",681,453,8],["bounties",530,466,0],["tavern",477,485,10],["job",382,419,-12],["armory",422,464,0,{material:"stone",roofMaterial:"slate"}],["companies",591,508,0,{material:"stone",roofMaterial:"clay"}],["stables",796,566,0],["training-yard",708,646,8],["caravan-contracts",826,483,-22,{w:48,d:32}],["track",576,623,0]],
  hills:[hill("elderfall-rise",560,257,195,32)],
  rivers:[river("elderfall-river",44,[[1150,-200],[1087,132],[1034,286],[1010,439],[975,610],[931,746],[869,925],[843,1080]])],
  districts:[district("high-burgh",[[359,267],[507,210],[676,219],[801,300],[862,397],[846,450],[588,419],[337,381]],132,12,20),district("south-burgh",[[337,407],[588,447],[854,475],[849,550],[776,665],[631,712],[485,638],[381,527]],145,12,21)],
  scenery:[grove("high-forest",rect(115,24,342,267),83),grove("east-forest",rect(1100,320,1270,680),63),field("river-farms",rect(910,231,977,495),7),garden("abbey-green",rect(503,327,535,367),6)],
  extras:[extra("shore-pier","pier",377,735,83,15,6,-42),extra("small-cog","ship",328,774,53,16,34,15,{rig:"square"}),extra("fishing-boat","ship",513,826,41,13,28,-29,{rig:"lateen"})],
  labels:[label("sea","WESTERN SEA",215,798,"water")]
});
// Alderwick is an open starter village, never a walled city. Its footpaths
// are local lanes, not invented world-road connections. Only actual village
// tavern and training services are represented by clickable landmarks.
const alderwick=plan({
  id:"site-035",name:"Alderwick",hex:[18,22],biome:"forest",seed:12983,kind:"village",coast:["northwest","west","southwest"],angle:-4,land:westCoast,
  view:[65,38,1100,675],
  roads:[road("village-lane",14,[[281,452],[410,419],[549,466],[693,458],[841,417]]),road("woodland-footpath",11,[[549,244],[527,331],[549,466],[534,581],[624,730]]),road("common-lane",12,[[352,589],[410,524],[534,581],[671,602],[763,542],[693,458]]),road("shore-footpath",9,[[281,452],[257,522],[239,591]])],
  lots:[["training-yard",649,533,-6,{w:103,d:66}],["tavern",744,337,12,{w:57,d:37,h:39,material:"stone",roofMaterial:"thatch",name:"Elin’s Tavern"}]],
  hills:[hill("village-rise",555,322,190,22)],
  districts:[district("village-lanes",[[345,352],[522,282],[689,319],[753,413],[804,529],[682,627],[522,632],[358,562],[313,459]],40,17,27)],
  scenery:[grove("alder-wood",rect(295,35,777,242),84),grove("eastern-wood",rect(862,210,1220,791),105),grove("southwood",rect(284,690,824,960),75),field("village-fields",rect(682,623,852,825),9),field("herb-patches",rect(690,266,828,339),8),garden("village-green",rect(462,472,511,521),4)],
  extras:[extra("village-hall","hall",606,391,47,30,25,8,{material:"timber",roofMaterial:"thatch"}),extra("shore-landing","pier",202,590,79,12,5,3),extra("small-fisher","ship",140,530,35,11,22,-28,{rig:"lateen"}),extra("smithy","forge",457,544,31,23,18,13)],
  labels:[label("sea","WESTERN SEA",120,370,"water"),label("common","VILLAGE COMMON",493,549)]
});
export const CITY_LAYOUTS={crownreach,
  [mistridge.id]:mistridge,[elderbrook.id]:elderbrook,[ashfall.id]:ashfall,[elderhaven.id]:elderhaven,
  [dustfall.id]:dustfall,[goldenhaven.id]:goldenhaven,[ashwatch.id]:ashwatch,[dusthaven.id]:dusthaven,
  [elderridge.id]:elderridge,[ashbrook.id]:ashbrook,[elderfall.id]:elderfall,[alderwick.id]:alderwick};
