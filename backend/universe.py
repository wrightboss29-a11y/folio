"""User-supplied October 10 snapshot. Group membership never asserts ownership."""
GROUPS = {
 'Tier 1 · Compute': 'NVDA AVGO MU INTC SMCI NBIS',
 'Tier 2 · Enterprise': 'MSFT META PLTR NOW TSLA RDDT',
 'Tier 3 · Optical': 'COHR LITE AAOI',
 'Tier 4 · Power': 'OKLO EOSE BE',
 'Tier 5 · Asymmetric': 'RUM VCX',
 'Leveraged · Tactical': 'AMZU BNKU NEBX RKLX SHPU TEMT MULL GGLL',
 'Leveraged · Interest': 'CRWU CRWG METU PLTU RDTL',
 'Researched · Ownership unconfirmed': 'CRWV IMAX AXON APP ZETA HIMS NNE CEG SMR',
 'Research stage': 'SE RIVN SYM CCJ ABB NEE ASTS SOFI',
 'Nuclear focus': 'CEG CCJ NEE OKLO SMR NNE BWXT UEC LEU',
 'Expanded AI': 'AMD TSM ARM MRVL CRDO ALAB AMAT LRCX ASML DELL HPE ANET CLS FN ORCL SNOW DDOG NET CRM AI VST TLN GEV IONQ RGTI CEG BWXT SMR',
 'Hedge counterweight': 'SGOV XLU AWK',
 'Sold · October 14': 'INTW FBL',
 'Needs verification': 'NOWL',
}
NAMES = {
 'NVDA':'NVIDIA','AVGO':'Broadcom','MU':'Micron Technology','INTC':'Intel','SMCI':'Super Micro Computer','NBIS':'Nebius Group',
 'MSFT':'Microsoft','META':'Meta Platforms','PLTR':'Palantir Technologies','NOW':'ServiceNow','TSLA':'Tesla','RDDT':'Reddit',
 'COHR':'Coherent','LITE':'Lumentum','AAOI':'Applied Optoelectronics','OKLO':'Oklo','EOSE':'Eos Energy','BE':'Bloom Energy',
 'RUM':'Rumble','VCX':'Fundrise Innovation Fund — identity unverified','AMZU':'Direxion Daily AMZN Bull','BNKU':'Bank leveraged product — verify instrument',
 'NEBX':'Nebius leveraged product','RKLX':'Rocket Lab leveraged product','SHPU':'Shopify leveraged product','TEMT':'Tempus leveraged product',
 'MULL':'Micron leveraged product','GGLL':'Alphabet leveraged product','CRWU':'CoreWeave leveraged product','CRWG':'CoreWeave leveraged product',
 'METU':'Meta leveraged product','PLTU':'Palantir leveraged product','RDTL':'Reddit leveraged product','CRWV':'CoreWeave','IMAX':'IMAX',
 'AXON':'Axon Enterprise','APP':'AppLovin','ZETA':'Zeta Global','HIMS':'Hims & Hers Health','NNE':'NANO Nuclear Energy','CEG':'Constellation Energy',
 'SMR':'NuScale Power','SE':'Sea Limited','RIVN':'Rivian','SYM':'Symbotic','CCJ':'Cameco','ABB':'ABB — listing needs verification',
 'NEE':'NextEra Energy','ASTS':'AST SpaceMobile','SOFI':'SoFi Technologies','BWXT':'BWX Technologies','UEC':'Uranium Energy','LEU':'Centrus Energy',
 'AMD':'Advanced Micro Devices','TSM':'Taiwan Semiconductor','ARM':'Arm Holdings','MRVL':'Marvell Technology','CRDO':'Credo Technology','ALAB':'Astera Labs',
 'AMAT':'Applied Materials','LRCX':'Lam Research','ASML':'ASML','DELL':'Dell Technologies','HPE':'Hewlett Packard Enterprise','ANET':'Arista Networks',
 'CLS':'Celestica','FN':'Fabrinet','ORCL':'Oracle','SNOW':'Snowflake','DDOG':'Datadog','NET':'Cloudflare','CRM':'Salesforce','AI':'C3.ai',
 'VST':'Vistra','TLN':'Talen Energy','GEV':'GE Vernova','IONQ':'IonQ','RGTI':'Rigetti Computing','SGOV':'iShares 0–3 Month Treasury Bond ETF',
 'XLU':'Utilities Select Sector SPDR','AWK':'American Water Works','INTW':'Previously held — sold','FBL':'Previously held — sold','NOWL':'Unconfirmed symbol',
}
def seed_instruments():
    result={}
    for group, symbols in GROUPS.items():
        for symbol in symbols.split():
            if symbol not in result:
                result[symbol]={'symbol':symbol,'name':NAMES.get(symbol,symbol),'groups':[],
                    'status':'sold' if symbol in ('INTW','FBL') else 'unverified' if symbol in ('VCX','NOWL','ABB','BNKU') else 'watching',
                    'verified':False,'cik':None}
            result[symbol]['groups'].append(group)
    for key,name in [('SOLARIS-UNRESOLVED','Solaris Energy'),('ATEPILAT-UNRESOLVED','Atepilat')]:
        result[key]={'symbol':key,'name':name,'groups':['Needs verification'],'status':'unverified','verified':False,'cik':None}
    return list(result.values())
RESEARCH_TOPICS=['Drone companies','Battery and solar companies','Space stocks','Humanoid and robotics stocks']
