# std/stats

What data says: means, percentiles, correlation, regression, histograms, distributions, tests. The names are those of Python's `statistics`, NumPy and SciPy. The names of [std/special](special.md) and std/math come with it.

Lists may hold floats or ints (`[]T` below). A function returns an error when there is too little data or a number is `nan` or infinite, and says which: `mean: number 3 is nan; leave out what is missing first: filter(xs, x => x - x == 0.0)`.

```
mean(xs []T) !float                      average(xs []T, weights []float) !float     with weights of 0 or more
median(xs []T) !float                    percentile(xs []T, q float) !float          q from 0 to 100
variance(xs) !float   stdev(xs) !float   of a sample: divided by n - 1
pvariance(xs) !float  pstdev(xs) !float  when xs is everything there is: divided by n
describe(xs []T) !Summary                .n .mean .stdev .min .p25 .median .p75 .max
histogram(xs []T, bins int) !Histogram   .counts []int, .edges []float (one more than bins)
histogram_edges(xs, edges []float) !Histogram     bins between edges of your own; what lies outside is not counted

covariance(xs, ys) !float                divided by n - 1
correlation(xs, ys) !float               Pearson's r
rankdata(xs) []float                     ranks from 1; equal numbers share the mean of theirs
linregress(xs, ys) !Regression           .slope .intercept .rvalue .pvalue .stderr .intercept_stderr

r := Running{}   running_add(r, x)       data in pieces: r.n r.mean r.min r.max, running_stdev(r) !float
running_merge(a, b Running) Running      what two of them saw together
```

- **Percentile**: position `(n - 1) * q / 100` of the sorted list, in a straight line between its neighbours; NumPy's `linear`, also called type 7. Excel's `PERCENTILE.INC` is the same. `median` is `percentile(xs, 50)`.
- **Histogram**: bins of the same width from the smallest number to the largest. A number on an edge belongs to the bin above it, except the largest one, which is in the last bin.
- **Sums carry their rounding errors along** (Knuth's exact sum), in four lanes, number i in lane i mod 4: a fixed order, so the bits are the same with vector instructions and without, on every system. This is why `mean` is right to the last digit or two and `stdev` does not suffer from numbers far from 0. `Running` uses Welford's method, with up to 2 digits less.
- `linregress` takes its errors from the residuals. With two points, or no spread in y, `pvalue` is 1.

## Distributions

```
norm_dist(mu, sigma)     t_dist(df)            chi2_dist(df)        f_dist(df1, df2)      gamma_dist(a, scale)
expon_dist(scale)        beta_dist(a, b)       binom_dist(n int, p) poisson_dist(mu)      all !Dist

d.pdf(x)     the density; for counts the probability of exactly x (d.pmf(k) is the same)
d.cdf(x)     the probability of x or less         d.sf(x)    of more than x, exact where cdf rounds to 1
d.ppf(p)     the inverse of cdf; for counts the smallest k with cdf(k) >= p
d.draw()     one random number                    d.rvs(n)   a list of n
```

```
import "std/stats"

fn main() ! {
	d := norm_dist(100, 15)?
	println(d.cdf(130), d.sf(130), d.ppf(0.975))
	random_seed(1)                      // the same numbers in every run
	xs := d.rvs(1000)
	println(describe(xs)?)
	println(mean_ci(xs, 0.95)?)
}
```

`gamma_dist` has the mean a * scale and `expon_dist` the mean scale, which is 1 / the rate. Parameters that make no sense are an error of the first call, so the others cannot fail; `ppf` of a p outside 0 to 1 stops the program, like an index out of range. For the far upper tail compute from below: the normal distribution is symmetric, so the x with 1e-20 above it is `-d.ppf(1e-20)`.

Random numbers come from `random_float`, so `random_seed` repeats them, on every system the same.

## Tests and intervals

Every test looks at both sides and returns a `TestResult` with `statistic`, `pvalue` and `df` (degrees of freedom, 0 where there are none).

```
ttest_1samp(xs, mu)                 is the mean different from mu?
ttest_ind(xs, ys, equal_var bool)   do two independent samples have different means? false is Welch's test, the safer choice
ttest_rel(xs, ys)                   the same for pairs, such as before and after
mannwhitneyu(xs, ys)                does one sample tend to be larger? only the order counts
pearsonr(xs, ys)  spearmanr(xs, ys) is there a correlation? of the numbers, or of their ranks
chisquare(observed, expected)       do counts differ from the expected ones? [] expects the same everywhere
chi2_contingency(table [][]T)       do the rows of a table of counts differ? 2x2 with the correction of Yates

mean_ci(xs, confidence) !Interval                 .low .high of the mean, by Student's t; confidence such as 0.95
proportion_ci(count int, n int, confidence)       the same for a share, by Wilson
```

`mannwhitneyu` is exact when a sample has at most 8 numbers and none are equal, and otherwise uses the normal distribution with corrections for ties and continuity: the rules of SciPy, whose results these are in every case that `tests/tools/diff_stats.py` tried.

## Accuracy and speed

The distributions agree with mpmath to 9e-14 or better, tails down to 1e-290 included, and to about 2e-16 in the middle; the normal distribution to 5e-16 everywhere. `linregress` gives the 14 digits that NIST certifies for its data set Norris. Nanoseconds for each of a million numbers, or for each call (`docs/bench/stats.lych`, `stats.py`; Ryzen 5 5600GT, other programs running):

| | std/stats | NumPy, SciPy |
|---|---|---|
| `mean` | 0.5 | 0.3 to 1.6, without the correction |
| `stdev` | 1.5 | 3.5 to 6 |
| `median` | 10.5 | 8.7 |
| `histogram`, 50 bins | 4.5 | 9.9 |
| `linregress` | 15 | 14 |
| `rankdata` | 119 | 164 |
| normal `cdf`, `ppf` | 50, 21 | 20, 44 |
| t `cdf`, `ppf` | 350, 2,070 | 490, 720 |
| gamma `cdf`, `ppf` | 180, 750 | 150, 1,040 |
| a normal, gamma random number | 38, 61 | 17, 30 |
| binomial, Poisson random number | 350, 70 | 61, 47 |

SciPy's numbers are for calls on whole arrays; one call of `stats.norm(10, 3).cdf(x)` takes 65,000.

There is no regression on several variables, no Kolmogorov-Smirnov test and no analysis of variance; `lstsq` of std/linalg gives the coefficients of the first without errors. [examples/measurements.lych](../../examples/measurements.lych) makes a report about any CSV file.
