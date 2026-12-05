// Plain-English guide for each indicator: what it is, how to read it, why it matters.
// Keyed by FRED series id ("ICSA_trend" = the 6-month claims trend used in Early warning).
window.INFO = {
  UNRATE: {
    what: "The share of people who want a job and are actively looking but don't have one. From the monthly household survey.",
    read: ["Below 4%: very tight job market", "4–5%: healthy, close to normal", "5–7%: weak; many people struggling to find work", "Above 7%: recession-level"],
    why: "The headline measure of how many people are being left out. It tends to rise after a downturn starts, so it confirms trouble more than it predicts it."
  },
  PAYEMS: {
    what: "How many jobs employers added or cut each month (the nonfarm payrolls number in the jobs report), averaged over 3 months to smooth out noise.",
    read: ["200k+ a month: strong hiring", "100–200k: solid", "0–100k: slow; may or may not keep up with population growth", "Below 0: the economy is losing jobs"],
    why: "The broadest monthly measure of whether the economy is growing. Often revised by 50–100k, so treat a single month with caution."
  },
  ICSA: {
    what: "How many people filed a new claim for unemployment benefits each week, averaged over 4 weeks. A real-time count of layoffs.",
    read: ["Below 225k: very few layoffs", "225–275k: normal", "275–350k: layoffs picking up", "350k+: recession-level layoffs"],
    why: "The fastest labor-market signal: it comes out every Thursday. Recessions usually show up here first."
  },
  ICSA_trend: {
    what: "How much weekly jobless claims (4-week average) have changed over the last 6 months, in percent.",
    read: ["Falling (negative): layoffs easing", "0 to +10%: stable", "+10 to +20%: layoffs rising; worth watching", "Above +20%: a classic pre-recession signal"],
    why: "The direction of layoffs matters more than the level. A sustained rise in claims has come before most recessions."
  },
  SAHMREALTIME: {
    what: "Claudia Sahm's recession rule: the 3-month average unemployment rate minus its lowest 3-month average over the previous 12 months.",
    read: ["Below 0.3: normal", "0.3–0.5: unemployment starting to climb; watch closely", "0.5+: historically, a recession has already begun"],
    why: "It crossed 0.5 near the start of every US recession since 1970. It confirms rather than predicts, and it misfired in 2024 when unemployment rose because more people were looking for work."
  },
  JTSHIR: {
    what: "Hires each month as a share of all jobs, from the Labor Department's job openings survey (JOLTS). Data starts in 2001 and runs about 5 weeks behind.",
    read: ["Above 4%: employers hiring briskly", "3.6–4%: normal", "Below 3.6%: hiring freeze; few new opportunities for job seekers"],
    why: "Shows the 'low hire, low fire' situation that unemployment alone can miss: people keep their jobs, but it's hard to get a new one."
  },
  GDPC1: {
    what: "Real gross domestic product: the total value of everything the economy produces, adjusted for inflation, compared with a year earlier.",
    read: ["Above 3%: strong growth", "1.5–3%: normal", "0–1.5%: sluggish", "Below 0: the economy is shrinking"],
    why: "The broadest scorecard of the economy, but quarterly and published with a delay, so it tells you about the recent past."
  },
  INDPRO: {
    what: "Output of factories, mines and utilities, compared with a year earlier.",
    read: ["Above 2%: industry expanding", "0–2%: modest", "Below 0: industrial slowdown or recession"],
    why: "Industry is a small part of the US economy but swings early and hard in downturns."
  },
  WEI: {
    what: "The New York Fed's Weekly Economic Index: 10 weekly data series combined and scaled to read like GDP growth.",
    read: ["Above 2.5%: solid growth", "1–2.5%: slow", "Below 1%: stalling", "Below 0: contraction"],
    why: "The closest thing to a real-time GDP estimate. It updates every week while GDP comes out once a quarter."
  },
  PCEPILFE: {
    what: "Core PCE inflation: how much prices rose over the past year, excluding food and energy. This is the Federal Reserve's preferred measure.",
    read: ["Around 2%: the Fed's target", "2–3%: above target; the Fed stays cautious", "Above 3%: too high; pressure for higher interest rates", "Below 1.5%: unusually weak"],
    why: "It drives Fed decisions on interest rates, which affect mortgages, loans and markets."
  },
  CPIAUCSL: {
    what: "Consumer Price Index: how much a typical basket of goods and services costs compared with a year earlier, including food and energy.",
    read: ["Around 2%: normal", "2–3%: a bit high", "3–5%: high; eating into paychecks", "Above 5%: very high"],
    why: "The inflation number people feel day to day. Gas and food make it swing more than core measures do."
  },
  T5YIFR: {
    what: "What bond markets expect average inflation to be over the five years starting five years from now.",
    read: ["2–2.5%: expectations anchored near the Fed's target", "Above 2.6%: markets doubt the Fed will get inflation down", "Below 1.8%: markets fear weak demand"],
    why: "If people expect high inflation, it tends to become self-fulfilling. Stable expectations mean the Fed is trusted."
  },
  GASREGW: {
    what: "Change in the average US price of regular gasoline compared with a year earlier.",
    read: ["Negative: gas getting cheaper (good for households)", "0–10%: normal drift", "Above 15%: a price shock that hits budgets and headline inflation"],
    why: "Gas is the most visible price in the economy. It moves headline inflation and consumer mood quickly."
  },
  NFCI: {
    what: "The Chicago Fed's National Financial Conditions Index: over 100 measures of how easy it is to borrow, from stock volatility to bank lending.",
    read: ["Below −0.5: loose; credit flowing easily", "−0.5 to 0: about average", "Above 0: tighter than average", "Above 1: financial stress, as in 2008"],
    why: "When credit tightens, businesses and households spend less a few months later."
  },
  T10Y2Y: {
    what: "The 10-year Treasury yield minus the 2-year yield.",
    read: ["Above 1%: normal, upward-sloping curve", "0–1%: flat; markets expect slower growth or rate cuts", "Below 0 (inverted): historically a recession warning"],
    why: "When short-term rates exceed long-term rates, it signals markets expect the Fed to cut because the economy will weaken."
  },
  T10Y3M: {
    what: "The 10-year Treasury yield minus the 3-month Treasury bill yield. The yield-curve version the New York Fed uses in its recession model.",
    read: ["Above 1%: normal", "0–1%: flattening; worth watching", "Below 0 (inverted): has come before every US recession since the late 1960s, usually 6–18 months ahead"],
    why: "One of the most reliable long-range recession signals, though recent inversions (2022–24) lasted a long time without one."
  },
  BAA10Y: {
    what: "The extra interest that medium-risk companies pay to borrow compared with the US government (Moody's Baa corporate bonds minus the 10-year Treasury).",
    read: ["Below 2%: lenders relaxed", "2–2.5%: normal", "2.5–3.5%: lenders getting nervous", "Above 3.5%: credit stress"],
    why: "Bond investors are quick to demand more when they fear defaults. Spreads usually widen before and during recessions."
  },
  RRSFS: {
    what: "Retail and restaurant sales adjusted for inflation, compared with a year earlier.",
    read: ["Above 3%: strong spending", "0–3%: normal", "Below 0: consumers pulling back"],
    why: "Consumer spending is about two-thirds of the US economy."
  },
  UMCSENT: {
    what: "The University of Michigan's monthly survey of how consumers feel about their finances and the economy.",
    read: ["Above 90: optimistic", "75–90: normal", "60–75: gloomy", "Below 60: very pessimistic (near record lows)"],
    why: "Mood can drive spending, but sentiment has often been gloomier than actual spending in recent years, partly because of inflation and politics."
  },
  DSPIC96: {
    what: "Household income after taxes, adjusted for inflation, compared with a year earlier.",
    read: ["Above 3%: strong gains in buying power", "1–3%: normal", "Below 1%: paychecks barely keeping up with prices", "Below 0: buying power shrinking"],
    why: "Shows whether households can keep spending without borrowing or drawing down savings."
  },
  HOUST: {
    what: "New homes started each month, at an annual pace (thousands).",
    read: ["Above 1,500k: building boom", "1,200–1,500k: normal", "Below 1,200k: weak", "Below 900k: housing slump"],
    why: "Housing reacts early to interest rates and often turns down well before the wider economy."
  },
  PERMIT: {
    what: "Permits issued for new homes, compared with a year earlier. Builders need a permit before they start.",
    read: ["Above +5%: building is picking up", "−5 to +5%: steady", "Below −10%: builders pulling back"],
    why: "One of the classic leading indicators: permits fall months before construction, and construction falls before the economy."
  },
  MORTGAGE30US: {
    what: "The average 30-year fixed mortgage rate (Freddie Mac weekly survey).",
    read: ["Below 4%: very cheap borrowing", "4–6%: normal", "6–7%: expensive; dampens home buying", "Above 7%: affordability squeeze"],
    why: "Higher rates make homes less affordable and keep owners from moving, which slows the housing market."
  },
  CSUSHPISA: {
    what: "The Case-Shiller national home price index, compared with a year earlier. Published with about a 2-month delay.",
    read: ["3–5%: healthy appreciation", "Above 8%: overheating", "0–3%: cooling", "Below 0: prices falling"],
    why: "Home values are most families' biggest asset, so they affect confidence and spending. The dashboard scores best near 4%."
  },
  MSACSR: {
    what: "How many months it would take to sell all new homes on the market at the current sales pace.",
    read: ["Below 4: very tight market", "4–6: balanced", "6–8: buyers' market building up", "Above 8: glut of unsold homes"],
    why: "Rising supply means builders will slow construction and may cut prices."
  },
  AWHMAN: {
    what: "The average weekly hours worked by factory employees.",
    read: ["Above 41.5 hrs: factories busy", "40.5–41.5: normal", "Below 40.5: hours being cut"],
    why: "Employers usually cut hours before they cut jobs, so shorter weeks are an early layoff signal."
  },
  NASDAQCOM: {
    what: "Change in the Nasdaq Composite stock index compared with a year earlier. Used because it has data back to 1971.",
    read: ["Above +15%: strong market", "0–15%: normal", "−10 to 0%: weak", "Below −20%: bear market"],
    why: "Stocks price in expectations about future profits, so they often fall before a recession. They also give many false alarms."
  },
  SP500: {
    what: "Change in the S&P 500 stock index (the 500 largest US companies) compared with a year earlier.",
    read: ["Above +15%: strong market", "0–15%: normal", "−10 to 0%: weak", "Below −20%: bear market"],
    why: "The benchmark for most retirement accounts. FRED only provides the last 10 years of it."
  },
  VIXCLS: {
    what: "The VIX 'fear gauge': how much volatility options traders expect in the S&P 500 over the next 30 days.",
    read: ["Below 15: calm", "15–20: normal", "20–30: nervous", "Above 30: fear or panic"],
    why: "Spikes when investors are scared. A sustained high VIX tends to go with tightening financial conditions."
  },
  W875RX1: {
    what: "Household income from work, businesses and investments, adjusted for inflation, excluding government benefits like Social Security and unemployment pay. Compared with a year earlier.",
    read: ["Above 3%: strong; households gaining real buying power", "1–3%: normal", "0–1%: barely keeping up with prices", "Below 0: real income shrinking (common in recessions)"],
    why: "One of the main measures the official recession dating committee watches. It shows whether spending is backed by earnings or by savings and borrowing."
  },
  PSAVERT: {
    what: "The share of after-tax income households save rather than spend.",
    read: ["Above 7%: plenty of room to absorb a shock", "5–7%: normal", "3.5–5%: thin; spending is stretching incomes", "Below 3.5%: very little buffer (as in 2005–07 and 2022)"],
    why: "A low saving rate means spending is running close to income, so a job loss or price shock forces cutbacks faster."
  },
  TNWBSHNO: {
    what: "Total household wealth (homes, stocks, savings minus debts) compared with a year earlier. Quarterly, published about 3 months after each quarter ends.",
    read: ["Above 8%: strong gains (usually stock or home price booms)", "3–8%: normal", "Below 0: wealth falling, which tends to make people spend less"],
    why: "Rising wealth lets people keep spending even when wages lag. It swings with markets, so it can reverse quickly and isn't a good predictor on its own."
  },
  DRCCLACBS: {
    what: "The share of credit card balances at US banks that are 30 or more days past due. Quarterly, from the Federal Reserve.",
    read: ["Below 3%: few households falling behind", "3–4%: normal", "4–5%: stress building", "Above 5%: widespread strain (peaked near 6.8% in 2009)"],
    why: "A direct sign of whether ordinary households can pay their bills. Unlike wealth, it doesn't depend on stock prices, and it reflects the people most likely to cut spending."
  },
  TDSP: {
    what: "Required household payments on mortgages and consumer debt as a share of after-tax income. Quarterly, from the Federal Reserve.",
    read: ["Below 10%: light debt burden", "10–11.5%: normal", "11.5–13%: stretched", "Above 13%: heavy (as before 2008)"],
    why: "When debt payments eat a big share of income, households have less room to keep spending through a downturn."
  },
};

// Guides for the K-shape panel (not single FRED series).
window.KINFO = {
  miss: {
    title: "Expected chance of missing a debt payment",
    what: "Each month the New York Fed asks about 1,300 households how likely they think it is that they'll miss a minimum debt payment in the next 3 months. Shown by household income, averaged over 3 months.",
    read: ["Under-$50k households usually say about 15–20%; above 20% is high", "Over-$100k households usually say 6–9%", "A widening gap between the two lines is the K-shape in action", "A rise in the lower line often comes before actual delinquencies rise"],
    why: "It's a forward-looking, by-income view of household strain that the hard data (which isn't split by income) can't give.",
    src: "Source: Survey of Consumer Expectations, New York Fed. Series starts in 2013."
  },
  expect: {
    title: "Expected income and spending growth by income",
    what: "How much households in each income group expect their household income and their household spending to grow over the next 12 months (median answer, 3-month average).",
    read: ["Spending growth expected above income growth means people expect to stretch: often prices, not extra buying", "The gap is usually widest for lower-income households", "Falling expected spending in one group is an early sign that group is pulling back"],
    why: "Shows whether each arm of the K expects to keep spending, and whether it expects its income to keep up.",
    src: "Source: Survey of Consumer Expectations, New York Fed."
  },
  pay: {
    title: "Real pay growth by pay level",
    what: "Usual weekly earnings of full-time workers at the 10th percentile, the median and the 90th percentile, adjusted for consumer prices. Quarterly, averaged over a year and compared with the year before to smooth out noise.",
    read: ["Above 0: pay is outpacing prices", "Below 0: pay is losing ground to inflation", "Lower-paid falling while higher-paid rises = a wage K", "Everyone moving together = no wage K"],
    why: "Paychecks are the main cushion for the lower arm, which holds little wealth. Falling real pay at the bottom means spending there depends on borrowing.",
    src: "Source: BLS Current Population Survey via FRED (LEU0252911200Q, LEU0252881500Q, LEU0252911500Q), deflated with CPI."
  },
  mood: {
    title: "Mood vs. spending",
    what: "Compares the University of Michigan consumer sentiment index with real (inflation-adjusted) consumer spending growth over the past year, each ranked against every month since 1990.",
    read: ["Both low: a real slowdown", "Sentiment far below spending: people feel worse than they act, often because higher earners keep spending while others feel squeezed", "This gap is at or near its widest on record when sentiment is in the bottom 5% and spending is average"],
    why: "A large gap is a sign the aggregate numbers are being carried by one group. It can close either way: mood recovers, or spending falls to meet it.",
    src: "Source: University of Michigan via FRED (UMCSENT); BEA via FRED (PCEC96)."
  },
  cards: {
    title: "Credit card delinquency rate",
    what: "The share of credit card balances at US banks that are 30 or more days past due. Quarterly, from the Federal Reserve.",
    read: ["Below 3%: few households falling behind", "3–4%: normal", "4–5%: stress building", "Above 5%: widespread strain (peaked near 6.8% in 2009)"],
    why: "The hard-data check on the survey: are people actually falling behind, not just worried about it?",
    src: "Source: Federal Reserve via FRED (DRCCLACBS)."
  },
  stocks: {
    title: "Who owns the stock market",
    what: "The share of all corporate equities and mutual fund shares held by the top 1% and the bottom 50% of households by wealth. Quarterly.",
    read: ["The top 1% hold about half of all stocks; the bottom half hold under 1%", "Rising top share = market gains flow mostly to the top", "This is the clearest K in the data"],
    why: "When stocks rise, spending by the wealthy rises with them (the wealth effect), propping up overall consumer spending. A market drop would remove that support fast.",
    src: "Source: Federal Reserve Distributional Financial Accounts via FRED (WFRBST01122, WFRBSB50203)."
  }
};
