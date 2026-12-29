//! Windows into a picture that can be turned and flipped without copying, as
//! numpy's slices are, and the small reductions the search for plots uses.

use std::ops::Range;

#[derive(Clone, Copy)]
pub struct View<'a, T> {
    data: &'a [T],
    start: isize,
    pub rows: usize,
    pub cols: usize,
    down: isize,
    right: isize,
}

/// The colours of a picture, or of a part of it.
pub type Pixels<'a> = View<'a, [u8; 3]>;

impl<'a, T: Copy> View<'a, T> {
    pub fn new(data: &'a [T], rows: usize, cols: usize) -> Self {
        assert_eq!(rows * cols, data.len(), "the view does not match its data");
        View { data, start: 0, rows, cols, down: cols as isize, right: 1 }
    }

    pub fn at(&self, row: usize, col: usize) -> T {
        debug_assert!(row < self.rows && col < self.cols);
        self.data[(self.start + row as isize * self.down + col as isize * self.right) as usize]
    }

    /// `view[rows, cols]`, limited to what there is.
    pub fn part(self, rows: Range<usize>, cols: Range<usize>) -> Self {
        let (top, left) = (rows.start.min(self.rows), cols.start.min(self.cols));
        View {
            start: self.start + top as isize * self.down + left as isize * self.right,
            rows: rows.end.min(self.rows).saturating_sub(top),
            cols: cols.end.min(self.cols).saturating_sub(left),
            ..self
        }
    }

    /// `view[rows]`.
    pub fn lines(self, rows: Range<usize>) -> Self {
        self.part(rows, 0..self.cols)
    }

    /// `view[::-1]`.
    pub fn flipped(self) -> Self {
        View { start: self.start + self.rows.saturating_sub(1) as isize * self.down, down: -self.down, ..self }
    }

    /// `view[:, ::-1]`.
    pub fn mirrored(self) -> Self {
        self.turned().flipped().turned()
    }

    /// `view.T`.
    pub fn turned(self) -> Self {
        View { rows: self.cols, cols: self.rows, down: self.right, right: self.down, ..self }
    }

    pub fn row(self, row: usize) -> impl Iterator<Item = T> + 'a
    where
        T: 'a,
    {
        (0..self.cols).map(move |col| self.at(row, col))
    }
}

/// The largest difference of the three channels.
pub fn contrast(a: [u8; 3], b: [i32; 3]) -> i32 {
    (0..3).map(|k| (i32::from(a[k]) - b[k]).abs()).max().unwrap()
}

pub fn pack(c: [u8; 3]) -> u32 {
    u32::from(c[0]) << 16 | u32::from(c[1]) << 8 | u32::from(c[2])
}

/// Colours in whole numbers, cut off as numpy's `astype(int)` does.
pub fn whole(colour: [f64; 3]) -> [i32; 3] {
    colour.map(|v| v as i32)
}

/// `np.median`; NaN without values.
pub fn median(mut values: Vec<f64>) -> f64 {
    values.sort_by(f64::total_cmp);
    match values.len() {
        0 => f64::NAN,
        n if n % 2 == 1 => values[n / 2],
        n => (values[n / 2 - 1] + values[n / 2]) / 2.0,
    }
}

/// `int(np.median(values))`.
pub fn median_position(values: impl Iterator<Item = usize>) -> usize {
    median(values.map(|v| v as f64).collect()) as usize
}

/// The median of each channel.
pub fn median_colour(colours: impl Iterator<Item = [u8; 3]>) -> [f64; 3] {
    let mut counts = [[0u32; 256]; 3];
    let mut total = 0u32;
    for colour in colours {
        total += 1;
        for k in 0..3 {
            counts[k][usize::from(colour[k])] += 1;
        }
    }
    if total == 0 {
        return [f64::NAN; 3];
    }
    counts.map(|count| {
        let place = |rank: u32| {
            let mut seen = 0;
            count.iter().position(|n| {
                seen += n;
                seen > rank
            })
        };
        let (low, high) = (place((total - 1) / 2).unwrap(), place(total / 2).unwrap());
        (low + high) as f64 / 2.0
    })
}

/// Runs of true as (start, exclusive end).
pub fn segments(flags: &[bool]) -> Vec<(usize, usize)> {
    let mut out = Vec::new();
    let mut start = None;
    for (i, flag) in flags.iter().copied().chain([false]).enumerate() {
        match (flag, start) {
            (true, None) => start = Some(i),
            (false, Some(first)) => {
                out.push((first, i));
                start = None;
            }
            _ => {}
        }
    }
    out
}

/// Start and (exclusive) end of the longest run of true in every row.
pub fn longest_runs(mask: View<bool>) -> (Vec<usize>, Vec<usize>) {
    (0..mask.rows)
        .map(|row| {
            let (mut current, mut best, mut end) = (0, 0, 0);
            for col in 0..mask.cols {
                current = if mask.at(row, col) { current + 1 } else { 0 };
                if current > best {
                    (best, end) = (current, col + 1);
                }
            }
            (end - best, end)
        })
        .unzip()
}

/// The share of `flags` that is true.
pub fn share(flags: impl Iterator<Item = bool>) -> f64 {
    let (count, total) = flags.fold((0usize, 0usize), |(c, n), flag| (c + usize::from(flag), n + 1));
    count as f64 / total as f64
}

/// `np.interp(x, 0..len, values)`.
pub fn interpolate(values: &[f64], x: f64) -> f64 {
    let last = values.len() - 1;
    let lower = (x.max(0.0) as usize).min(last);
    if lower == last {
        return values[last];
    }
    values[lower] + (values[lower + 1] - values[lower]) * (x.max(0.0) - lower as f64)
}

/// `count` colours in even steps along `table`.
pub fn resample(table: &[[f64; 3]], count: usize) -> Vec<[f64; 3]> {
    let channels: [Vec<f64>; 3] = std::array::from_fn(|k| table.iter().map(|c| c[k]).collect());
    crate::radio::numeric::linspace(0.0, table.len() as f64 - 1.0, count)
        .into_iter()
        .map(|x| std::array::from_fn(|k| interpolate(&channels[k], x)))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_view_turns_and_flips_like_numpy() {
        let data: Vec<i32> = (0..12).collect();
        let v = View::new(&data, 3, 4);
        let all = |v: View<i32>| (0..v.rows).map(|r| v.row(r).collect::<Vec<_>>()).collect::<Vec<_>>();
        assert_eq!(all(v.flipped())[0], [8, 9, 10, 11]);
        assert_eq!(all(v.mirrored())[0], [3, 2, 1, 0]);
        assert_eq!(all(v.turned())[1], [1, 5, 9]);
        assert_eq!(all(v.part(1..9, 2..3)), [[6], [10]]);
        assert_eq!(all(v.part(1..3, 1..3).flipped().turned()), [[9, 5], [10, 6]]);
        assert_eq!(v.part(5..9, 0..4).rows, 0);
    }

    #[test]
    fn runs_and_medians() {
        assert_eq!(segments(&[true, false, true, true]), [(0, 1), (2, 4)]);
        let mask = [false, true, true, false, true, true];
        assert_eq!(longest_runs(View::new(&mask, 1, 6)), (vec![1], vec![3]));
        assert_eq!(median(vec![3.0, 1.0, 2.0, 10.0]), 2.5);
        assert_eq!(median_colour([[1, 9, 5], [3, 9, 6]].into_iter()), [2.0, 9.0, 5.5]);
        assert_eq!(resample(&[[0.0; 3], [10.0; 3]], 3)[1], [5.0; 3]);
    }
}
