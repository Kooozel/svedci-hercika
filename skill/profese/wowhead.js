// Spusť v prohlížeči na https://www.wowhead.com/forever/skill=<id>/<profese> (javascript_tool).
// Vrátí všechny recepty profese (i na skill 300, kvůli zisku) jako kompaktní JSON; ulož ho beze změny do recepty/<Profese>.json.
// Recept: [id, jméno, učí se od, barvy [oranž, žlutá, zelená, šedá], suroviny [[item, ks]],
//          výrobek [item, min, max], zdroj receptu, cena u trenéra, plán [item, zdroj, odkud, typ, id],
//          specializace (jméno nebo null)]
// Zdroj (Wowhead): 1 craft, 2 drop, 4 quest, 5 vendor, 6 trenér, 16 rybaření.
{const L = g_listviews, plans = {};
for (const p of L['recipe-items'].data) {
  const sm = (p.sourcemore || [])[0] || {};
  plans[p.name.replace(/^[A-Za-z]+: /, '')] = [p.id, p.source || [], sm.n || null, sm.t || null, sm.ti || null];
}
const spec = r => r.specialization && g_spells[r.specialization] ? g_spells[r.specialization].name_enus : null;
JSON.stringify({profese: document.title.split(' - ')[0], stazeno: new Date().toISOString().slice(0, 10),
  recipes: L.recipes.data.filter(r => r.colors).map(r => [r.id, r.name, r.learnedat, r.colors, r.reagents || [],
    r.creates || null, r.source || [], r.trainingcost || null, plans[r.name] || null, spec(r)])});}
