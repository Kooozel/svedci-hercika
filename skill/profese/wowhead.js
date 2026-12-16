// Spusť v prohlížeči na https://www.wowhead.com/forever/skill=<id>/<profese> (javascript_tool).
// Na první řádek doplň rozsah skillu a specializaci postavy (null = žádná).
// Vrátí kompaktní JSON; ulož ho beze změny do recepty.json pro cesta.py.
// Recept: [id, jméno, učí se od, barvy [oranž, žlutá, zelená, šedá], suroviny [[item, ks]],
//          výrobek [item, min, max], zdroj receptu, cena u trenéra, plán [item, zdroj, odkud, typ, id]]
// Zdroj (Wowhead): 1 craft, 2 drop, 4 quest, 5 vendor, 6 trenér, 16 rybaření.
{const OD = 0, DO = 300, SPEC = null;
const L = g_listviews, plans = {}, vynechano = {};
const rec = L.recipes.data.filter(r => {
  if (!r.colors || r.learnedat >= DO || r.colors[3] <= OD) return false;
  const s = r.specialization && g_spells[r.specialization] ? g_spells[r.specialization].name_enus : null;
  if (s && s !== SPEC) { vynechano[s] = (vynechano[s] || 0) + 1; return false; }
  return true;
});
for (const p of L['recipe-items'].data) {
  const sm = (p.sourcemore || [])[0] || {};
  plans[p.name.replace(/^[A-Za-z]+: /, '')] = [p.id, p.source || [], sm.n || null, sm.t || null, sm.ti || null];
}
JSON.stringify({od: OD, do: DO, spec: SPEC, vynechano, recipes: rec.map(r => [r.id, r.name, r.learnedat, r.colors,
  r.reagents || [], r.creates || null, r.source || [], r.trainingcost || null, plans[r.name] || null])});}
