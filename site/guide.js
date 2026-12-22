const letter = (y) => `<a href="https://www.berkshirehathaway.com/letters/${y}.html">${y} letter</a>`;

export const guide = () => `<article class="guide">
<h1>How it works</h1>
<p class="lede">A stock is a share of a business. The screen asks what an owner of the whole business could take out each year, how good and how durable that business is, and only then whether the price is sensible.</p>

<h2>Owner earnings</h2>
<div class="formula">(a) reported earnings + (b) non-cash charges − (c) spending needed to stand still</div>
<p>Buffett set this out in his ${letter(1986)}. Accounting profit subtracts depreciation, which is a bookkeeping charge for equipment bought in the past. Owner earnings put that charge back, then take off what the business really has to spend on plant and equipment, on average, to hold its competitive position and its volume.</p>
<p>Think of a delivery firm that earns $100,000 and records $30,000 of van depreciation. If keeping the fleet going costs $30,000 a year, the owner can take $100,000. If van prices have risen and it costs $50,000, the owner can take only $80,000, whatever the income statement says.</p>
<p>Two choices here follow his reasoning. Stock-based pay is not added back, because he argues in the ${letter(1992)} that it is a real cost even though no cash changes hands. Write-downs are added back, as non-cash charges.</p>

<h2>Estimating (c)</h2>
<p>No company reports maintenance spending. Buffett calls it a guess, sometimes a very hard one, and still prefers it to a precise figure that answers the wrong question. The site offers three guesses:</p>
<dl>
<dt>Average total capital spending</dt><dd>Five years of capital spending as a share of sales, applied to today's sales. It treats every dollar as maintenance, so it is hard on companies that are expanding. This is the default.</dd>
<dt>Depreciation</dt><dd>Assumes wear and tear costs what the accounts say. Owner earnings then roughly equal reported earnings. It flatters companies whose replacement costs have risen, and it counts amortization from acquisitions as if it had to be spent again.</dd>
<dt>Greenwald</dt><dd>From Bruce Greenwald of Columbia. It works out how much plant the company needs per dollar of sales, multiplies that by the rise in sales to get growth spending, and calls the rest maintenance. It can be too generous when sales grew through acquisitions.</dd>
</dl>
<p>If a company looks attractive under one method only, the case rests on that guess. You can also subtract growth in working capital (stock and unpaid bills, less what is owed to suppliers), which Buffett says belongs in (c) when the business needs it to hold its position.</p>

<h2>The quality tests</h2>
<p>The ideas come from the letters or from standard analysis. The cut-offs are common rules of thumb chosen for this site.</p>
<dl>
<dt>Profitable every year</dt><dd>Looks for proven earning power over the last ten years, instead of a forecast of it.</dd>
<dt>Return on equity, 15% or more</dt><dd>Net income divided by shareholders' equity. In the ${letter(1979)} Buffett calls a high return on equity, without undue debt or accounting tricks, the main test of management, ahead of growth in earnings per share. Earnings per share can rise just because profits were kept, as a savings account's interest does. The site uses the ten-year median.</dd>
<dt>Return on capital, 12% or more</dt><dd>Operating profit after tax, divided by equity plus debt minus cash. Where a company gives no operating profit, the site uses profit before tax and interest. It catches companies whose return on equity comes from borrowing. This is a standard measure, not one of his. The coloured strips show it year by year.</dd>
<dt>Owner earnings growing 5% a year</dt><dd>The slope of a trend line through ten years, which is steadier than comparing the first year with the last. Growth is not good in itself: the ${letter(1992)} points out that it destroys value when the extra capital earns poor returns.</dd>
<dt>Debt under 4 years of owner earnings</dt><dd>How long it would take to clear all borrowings. Berkshire's ${letter(1983)} says it would pass up interesting opportunities before over-borrowing.</dd>
<dt>Steady operating margin</dt><dd>The usual swing in the margin is no more than a quarter of its average. Steady margins hint at pricing power, one sign of a competitive moat.</dd>
<dt>Share count flat or falling</dt><dd>New shares shrink your slice. The count starts after any doubling, such as a stock market listing.</dd>
<dt>Each $1 kept added $1 of value</dt><dd>Profits not paid out should raise the market value by at least as much. The ${letter(1983)} sets this test for Berkshire over rolling five-year periods. Here it covers up to ten years, per share. It depends on where the share price happens to start and end.</dd>
</dl>

<h2>What it might be worth</h2>
<p>The ${letter(1992)} takes John Burr Williams's rule: a business is worth all the cash it will ever give its owners, discounted to today. The site starts from owner earnings, grows them for ten years, then at a slow rate forever, and discounts everything back.</p>
<p>The growth assumption is the company's own trend, never above a cap you set, because very few businesses grow fast for a decade. The 9% discount rate is a placeholder for the return you want. Small changes to either move the answer a lot, so move the sliders and look at the range.</p>
<p><b>Margin of safety</b> is the gap you insist on between that value and the price. The same letter calls the principle the cornerstone of investment success. It protects you from your own guesses.</p>
<p><b>Growth the price assumes</b> turns the sum around. Given today's price, how fast must owner earnings grow to justify it? It is often easier to judge whether 14% for ten years is believable than to say what a share is worth.</p>

<h2>What a screen can't tell you</h2>
<ul>
<li>Whether the moat will last, whether managers are honest, and whether you understand the business. Those need the annual report.</li>
<li>Anything before about 2009, when companies began filing data the SEC publishes in machine-readable form.</li>
<li>How the companies that failed or left the index did. Today's S&amp;P 500 is a list of survivors, so high past returns partly reflect how the list was picked.</li>
<li>Banks and insurers through owner earnings. The site judges them on return on equity, share count and retained earnings only.</li>
<li>Figures filed under unusual tags. Some lines may be missing or wrong. Anything surprising deserves a look at the 10-K.</li>
</ul>
<p>Accounting figures are annual, and up to about 15 months old before a new annual report arrives. Prices update when the site rebuilds.</p>
</article>`;
