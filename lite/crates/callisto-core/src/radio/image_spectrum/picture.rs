//! Reading a picture: its colours, and the palette when it has one.

use std::io::{Cursor, Read};
use std::path::{Path, PathBuf};

use image::codecs::bmp::BmpDecoder;
use image::{DynamicImage, ImageDecoder, ImageFormat, ImageReader, Limits};

use super::view::{Pixels, View};

pub const IMAGE_SUFFIXES: [&str; 7] = [".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp"];
const MAX_IMAGE_PIXELS: u64 = 60_000_000;

pub fn is_image_path(path: &str) -> bool {
    let lower = path.to_lowercase();
    IMAGE_SUFFIXES.iter().any(|suffix| lower.ends_with(suffix))
}

/// The indices of a palette picture and the colours they stand for.
#[derive(Clone, Debug, PartialEq)]
pub struct Palette {
    pub index: Vec<u8>,
    pub colours: Vec<[u8; 3]>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct SourceImage {
    pub width: usize,
    pub height: usize,
    /// Row by row from the top.
    pub rgb: Vec<[u8; 3]>,
    pub name: String,
    pub sha256: String,
    pub palette: Option<Palette>,
    /// JPEG: the colours are only roughly those that were drawn.
    pub lossy: bool,
    pub path: Option<PathBuf>,
}

impl SourceImage {
    pub fn pixels(&self) -> Pixels<'_> {
        View::new(&self.rgb, self.height, self.width)
    }

    /// A picture that is already in memory, such as one from the clipboard
    /// (rows of RGBA from the top).
    pub fn from_rgba(width: usize, height: usize, rgba: &[u8], name: &str) -> Result<SourceImage, String> {
        check_size(width as u64, height as u64)?;
        if rgba.len() != width * height * 4 {
            return Err("The image could not be read: unknown image format".into());
        }
        Ok(SourceImage {
            width,
            height,
            rgb: rgba.as_chunks::<4>().0.iter().map(|p| over_white([p[0], p[1], p[2]], p[3])).collect(),
            name: name.to_owned(),
            sha256: sha256_hex(rgba),
            palette: None,
            lossy: false,
            path: None,
        })
    }
}

fn check_size(width: u64, height: u64) -> Result<(), String> {
    if width.saturating_mul(height) > MAX_IMAGE_PIXELS {
        return Err(format!("The image is too large ({width} x {height} pixels)."));
    }
    if width.min(height) < 16 {
        return Err("The image is too small to hold a spectrum.".into());
    }
    Ok(())
}

fn over_white(colour: [u8; 3], alpha: u8) -> [u8; 3] {
    let a = u32::from(alpha);
    colour.map(|v| ((u32::from(v) * a + 255 * (255 - a) + 127) / 255) as u8)
}

/// Read a picture file.
pub fn load_image(path: &Path) -> Result<SourceImage, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("The image could not be read: {e}"))?;
    let name = path.file_name().map_or_else(|| "image".into(), |n| n.to_string_lossy().into_owned());
    let mut image = load_image_bytes(&bytes, &name)?;
    image.path = Some(path.to_owned());
    Ok(image)
}

/// Read a picture from the bytes of its file.
pub fn load_image_bytes(bytes: &[u8], name: &str) -> Result<SourceImage, String> {
    let failed = |e: &dyn std::fmt::Display| format!("The image could not be read: {e}");
    let format =
        image::guess_format(bytes).map_err(|_| "The image could not be read: unknown image format".to_owned())?;
    let decoded = match format {
        ImageFormat::Gif => gif_picture(bytes)?,
        ImageFormat::Png => png_palette(bytes)?,
        ImageFormat::Bmp => bmp_palette(bytes)?,
        ImageFormat::Tiff => tiff_palette(bytes)?,
        _ => None,
    };
    let decoded = match decoded {
        Some(decoded) => decoded,
        None => {
            let mut reader = ImageReader::with_format(Cursor::new(bytes), format);
            let mut limits = Limits::default();
            limits.max_alloc = Some(MAX_IMAGE_PIXELS * 8);
            reader.limits(limits);
            let mut decoder = reader.into_decoder().map_err(|e| failed(&e))?;
            let (width, height) = decoder.dimensions();
            check_size(width.into(), height.into())?;
            let orientation = decoder.orientation().map_err(|e| failed(&e))?;
            let mut picture = DynamicImage::from_decoder(decoder).map_err(|e| failed(&e))?;
            picture.apply_orientation(orientation);
            Decoded {
                width: picture.width() as usize,
                height: picture.height() as usize,
                rgb: colours(&picture),
                palette: None,
            }
        }
    };
    check_size(decoded.width as u64, decoded.height as u64)?;
    Ok(SourceImage {
        width: decoded.width,
        height: decoded.height,
        rgb: decoded.rgb,
        name: name.to_owned(),
        sha256: sha256_hex(bytes),
        palette: decoded.palette,
        lossy: format == ImageFormat::Jpeg,
        path: None,
    })
}

struct Decoded {
    width: usize,
    height: usize,
    rgb: Vec<[u8; 3]>,
    palette: Option<Palette>,
}

/// The colours over white; 16-bit greyscale keeps the range that is used.
fn colours(picture: &DynamicImage) -> Vec<[u8; 3]> {
    if let DynamicImage::ImageLuma16(grey) = picture {
        let (low, high) = grey.iter().fold((u16::MAX, 0), |(lo, hi), v| (lo.min(*v), hi.max(*v)));
        let span = f64::from(high) - f64::from(low);
        let level = |v: u16| if span > 0.0 { (f64::from(v - low) / span * 255.0).round_ties_even() as u8 } else { 0 };
        return grey.iter().map(|v| [level(*v); 3]).collect();
    }
    picture.to_rgba8().as_raw().as_chunks::<4>().0.iter().map(|p| over_white([p[0], p[1], p[2]], p[3])).collect()
}

/// A picture of palette indices. `alpha` holds the opacity of the first colours.
fn indexed(width: usize, height: usize, index: Vec<u8>, colours: Vec<[u8; 3]>, alpha: &[u8]) -> Decoded {
    let shown: Vec<[u8; 3]> = (0..256)
        .map(|i| over_white(colours.get(i).copied().unwrap_or_default(), alpha.get(i).copied().unwrap_or(255)))
        .collect();
    let rgb = index.iter().map(|i| shown[usize::from(*i)]).collect();
    Decoded { width, height, rgb, palette: Some(Palette { index, colours }) }
}

/// A palette that is just the greys in order says no more than their brightness.
fn without_grey_ramp(mut decoded: Decoded) -> Decoded {
    let ramp = |p: &Palette| p.colours.iter().enumerate().all(|(i, c)| *c == [i as u8; 3]);
    if decoded.palette.as_ref().is_some_and(ramp) {
        decoded.palette = None;
    }
    decoded
}

fn triples(bytes: &[u8]) -> Vec<[u8; 3]> {
    bytes.as_chunks::<3>().0.to_vec()
}

/// The first picture of a GIF.
fn gif_picture(bytes: &[u8]) -> Result<Option<Decoded>, String> {
    let failed = |e: gif::DecodingError| format!("The image could not be read: {e}");
    let mut options = gif::DecodeOptions::new();
    options.set_color_output(gif::ColorOutput::Indexed);
    let mut decoder = options.read_info(bytes).map_err(failed)?;
    let (width, height) = (usize::from(decoder.width()), usize::from(decoder.height()));
    check_size(width as u64, height as u64)?;
    let global = decoder.global_palette().map(triples);
    let Some(frame) = decoder.read_next_frame().map_err(failed)? else {
        return Err("The image could not be read: unknown image format".into());
    };
    let palette = frame.palette.as_deref().map(triples).or(global).unwrap_or_default();
    let mut index = vec![frame.transparent.unwrap_or(0); width * height];
    let (left, top) = (usize::from(frame.left), usize::from(frame.top));
    for (row, line) in frame.buffer.chunks(usize::from(frame.width).max(1)).enumerate() {
        let shown = line.len().min(width.saturating_sub(left));
        if top + row < height && shown > 0 {
            let start = (top + row) * width + left;
            index[start..start + shown].copy_from_slice(&line[..shown]);
        }
    }
    let mut alpha = [255u8; 256];
    if let Some(clear) = frame.transparent {
        alpha[usize::from(clear)] = 0;
    }
    Ok(Some(without_grey_ramp(indexed(width, height, index, palette, &alpha))))
}

/// A PNG with a palette; None for any other.
fn png_palette(bytes: &[u8]) -> Result<Option<Decoded>, String> {
    let failed = |e: png::DecodingError| format!("The image could not be read: {e}");
    let mut decoder = png::Decoder::new(Cursor::new(bytes));
    decoder.set_transformations(png::Transformations::IDENTITY);
    let mut reader = decoder.read_info().map_err(failed)?;
    let info = reader.info();
    if info.color_type != png::ColorType::Indexed {
        return Ok(None);
    }
    let (width, height, bits) = (info.width as usize, info.height as usize, info.bit_depth as usize);
    check_size(width as u64, height as u64)?;
    let palette = info.palette.as_deref().map(triples).unwrap_or_default();
    let alpha = info.trns.as_deref().unwrap_or_default().to_vec();
    let Some(size) = reader.output_buffer_size() else {
        return Err("The image could not be read: unknown image format".into());
    };
    let mut buffer = vec![0; size];
    let frame = reader.next_frame(&mut buffer).map_err(failed)?;
    let mut index = Vec::with_capacity(width * height);
    for line in buffer[..frame.buffer_size()].chunks(frame.line_size) {
        index.extend((0..width).map(|x| match bits {
            8 => line[x],
            _ => (line[x * bits / 8] >> (8 - bits - x * bits % 8)) & ((1u16 << bits) - 1) as u8,
        }));
    }
    Ok(Some(indexed(width, height, index, palette, &alpha)))
}

/// A BMP with a palette; None for any other.
fn bmp_palette(bytes: &[u8]) -> Result<Option<Decoded>, String> {
    let failed = |e: image::ImageError| format!("The image could not be read: {e}");
    let mut decoder = BmpDecoder::new(Cursor::new(bytes)).map_err(failed)?;
    let Some(palette) = decoder.get_palette().map(<[[u8; 3]]>::to_vec) else { return Ok(None) };
    let (width, height) = decoder.dimensions();
    check_size(width.into(), height.into())?;
    decoder.set_indexed_color(true);
    let mut index = vec![0; decoder.total_bytes() as usize];
    decoder.read_image(&mut index).map_err(failed)?;
    Ok(Some(without_grey_ramp(indexed(width as usize, height as usize, index, palette, &[]))))
}

/// An 8-bit TIFF with a palette; None for any other. The library reads such a
/// file only when its directory calls the indices greys.
fn tiff_palette(bytes: &[u8]) -> Result<Option<Decoded>, String> {
    let little = bytes.starts_with(b"II");
    let number = |at: usize, size: usize| -> Option<usize> {
        let raw = bytes.get(at..at + size)?;
        let digits = raw.iter().map(|b| usize::from(*b));
        Some(if little { digits.rev().fold(0, |n, b| n << 8 | b) } else { digits.fold(0, |n, b| n << 8 | b) })
    };
    let entries = || -> Option<(Option<usize>, Option<usize>)> {
        if number(2, 2)? != 42 {
            return None;
        }
        let directory = number(4, 4)?;
        let (mut interpretation, mut map) = (None, None);
        for i in 0..number(directory, 2)? {
            let entry = directory + 2 + 12 * i;
            match number(entry, 2)? {
                // PhotometricInterpretation 3: the samples are indices.
                262 if number(entry + 8, 2)? == 3 => interpretation = Some(entry + 8),
                // ColorMap: 256 reds, greens and blues of 16 bits.
                320 if number(entry + 4, 4)? == 768 => map = number(entry + 8, 4),
                _ => {}
            }
        }
        Some((interpretation, map))
    };
    let Some((Some(interpretation), Some(map))) = entries() else { return Ok(None) };
    let sample = |i: usize| number(map + 2 * i, 2).map(|v| (v >> 8) as u8);
    let palette: Option<Vec<[u8; 3]>> =
        (0..256).map(|i| Some([sample(i)?, sample(256 + i)?, sample(512 + i)?])).collect();
    let Some(palette) = palette else { return Ok(None) };
    let mut as_grey = bytes.to_vec();
    as_grey[interpretation..interpretation + 2].copy_from_slice(if little { &[1, 0] } else { &[0, 1] });
    let mut reader = ImageReader::with_format(Cursor::new(as_grey), ImageFormat::Tiff);
    reader.limits(Limits::default());
    match reader.decode() {
        Ok(DynamicImage::ImageLuma8(grey)) => {
            let (width, height) = (grey.width() as usize, grey.height() as usize);
            Ok(Some(indexed(width, height, grey.into_raw(), palette, &[])))
        }
        Ok(_) => Ok(None),
        Err(e) => Err(format!("The image could not be read: {e}")),
    }
}

/// SHA-256 (FIPS 180-4) in lower-case hexadecimal, to name the picture a file came from.
pub fn sha256_hex(mut data: impl Read) -> String {
    const ROUND: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98,
        0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8,
        0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
        0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut state: [u32; 8] =
        [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    let mut message = Vec::new();
    // Reading from memory cannot fail.
    let _ = data.read_to_end(&mut message);
    let bits = message.len() as u64 * 8;
    message.push(0x80);
    message.resize((message.len() + 8).next_multiple_of(64) - 8, 0);
    message.extend(bits.to_be_bytes());
    for block in message.as_chunks::<64>().0 {
        let mut w = [0u32; 64];
        for (word, raw) in w.iter_mut().zip(block.as_chunks::<4>().0) {
            *word = u32::from_be_bytes(*raw);
        }
        for i in 16..64 {
            let (a, b) = (w[i - 15], w[i - 2]);
            let s0 = a.rotate_right(7) ^ a.rotate_right(18) ^ (a >> 3);
            let s1 = b.rotate_right(17) ^ b.rotate_right(19) ^ (b >> 10);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = state;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let choice = (e & f) ^ (!e & g);
            let t1 = h.wrapping_add(s1).wrapping_add(choice).wrapping_add(ROUND[i]).wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let t2 = s0.wrapping_add((a & b) ^ (a & c) ^ (b & c));
            (h, g, f, e, d, c, b, a) = (g, f, e, d.wrapping_add(t1), c, b, a, t1.wrapping_add(t2));
        }
        for (value, add) in state.iter_mut().zip([a, b, c, d, e, f, g, h]) {
            *value = value.wrapping_add(add);
        }
    }
    state.iter().map(|v| format!("{v:08x}")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checksums_are_those_of_the_standard() {
        assert_eq!(sha256_hex(&b""[..]), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(sha256_hex(&b"abc"[..]), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        let long = b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
        assert_eq!(sha256_hex(&long[..]), "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    }

    fn picture(width: u32, height: u32) -> image::RgbaImage {
        image::RgbaImage::from_fn(width, height, |x, y| image::Rgba([x as u8 * 4, y as u8 * 4, 90, 255]))
    }

    fn encoded(picture: &DynamicImage, format: ImageFormat) -> Vec<u8> {
        let mut out = Cursor::new(Vec::new());
        picture.write_to(&mut out, format).unwrap();
        out.into_inner()
    }

    #[test]
    fn every_format_gives_the_same_colours() {
        let rgb = DynamicImage::ImageRgba8(picture(40, 30)).to_rgb8();
        let drawn = DynamicImage::ImageRgb8(rgb);
        for format in [ImageFormat::Png, ImageFormat::Bmp, ImageFormat::Tiff, ImageFormat::Jpeg] {
            let read = load_image_bytes(&encoded(&drawn, format), "a").unwrap();
            assert_eq!((read.width, read.height, read.palette.is_some()), (40, 30, false), "{format:?}");
            assert_eq!(read.lossy, format == ImageFormat::Jpeg);
            let [r, g, b] = read.pixels().at(20, 10);
            let near = |a: u8, b: u8| a.abs_diff(b) <= if read.lossy { 12 } else { 0 };
            assert!(near(r, 40) && near(g, 80) && near(b, 90), "{format:?}: {r} {g} {b}");
        }
    }

    #[test]
    fn a_palette_is_kept() {
        let palette: Vec<u8> = (0..=255u8).flat_map(|i| [i, 255 - i, 10]).collect();
        let index: Vec<u8> = (0..20 * 32u32).map(|i| (i % 200) as u8).collect();
        let colour = |i: u8| [i, 255 - i, 10];

        let mut png = Vec::new();
        let mut encoder = png::Encoder::new(&mut png, 32, 20);
        encoder.set_color(png::ColorType::Indexed);
        encoder.set_palette(palette.clone());
        encoder.write_header().unwrap().write_image_data(&index).unwrap();

        let mut gif = Vec::new();
        let mut encoder = gif::Encoder::new(&mut gif, 32, 20, &palette).unwrap();
        let frame = gif::Frame { width: 32, height: 20, buffer: (&index).into(), ..Default::default() };
        encoder.write_frame(&frame).unwrap();
        drop(encoder);

        for bytes in [png, gif, palette_tiff(&index, 32, 20)] {
            let read = load_image_bytes(&bytes, "a").unwrap();
            let palette = read.palette.as_ref().unwrap();
            assert_eq!(palette.index, index);
            assert_eq!(palette.colours[7], colour(7));
            assert_eq!(read.rgb[130], colour(130));
        }
    }

    /// The smallest TIFF with a palette: one strip, little-endian.
    fn palette_tiff(index: &[u8], width: u16, height: u16) -> Vec<u8> {
        let map: Vec<u16> =
            (0..3u16).flat_map(|k| (0..256u16).map(move |i| [i, 255 - i, 10][k as usize] * 257)).collect();
        let mut out = b"II*\0".to_vec();
        let (strip, colours) = (8u32, 8 + index.len() as u32);
        let directory = colours + 1536;
        out.extend(directory.to_le_bytes());
        out.extend(index);
        out.extend(map.iter().flat_map(|v| v.to_le_bytes()));
        let entries: [(u16, u16, u32, u32); 9] = [
            (256, 3, 1, width.into()),
            (257, 3, 1, height.into()),
            (258, 3, 1, 8),
            (259, 3, 1, 1),
            (262, 3, 1, 3),
            (273, 4, 1, strip),
            (278, 3, 1, height.into()),
            (279, 4, 1, index.len() as u32),
            (320, 3, 768, colours),
        ];
        out.extend((entries.len() as u16).to_le_bytes());
        for (tag, kind, count, value) in entries {
            out.extend(tag.to_le_bytes());
            out.extend(kind.to_le_bytes());
            out.extend(count.to_le_bytes());
            out.extend(value.to_le_bytes());
        }
        out.extend([0; 4]);
        out
    }

    #[test]
    fn clear_pixels_are_white_and_deep_greys_are_stretched() {
        let mut clear = picture(20, 20);
        clear.put_pixel(0, 0, image::Rgba([10, 20, 30, 0]));
        let read = load_image_bytes(&encoded(&DynamicImage::ImageRgba8(clear), ImageFormat::Png), "a").unwrap();
        assert_eq!((read.rgb[0], read.rgb[1]), ([255; 3], [4, 0, 90]));

        let deep = image::ImageBuffer::from_fn(20, 20, |x, _| image::Luma([1000 + 10 * x as u16]));
        let read = load_image_bytes(&encoded(&DynamicImage::ImageLuma16(deep), ImageFormat::Png), "a").unwrap();
        assert_eq!((read.rgb[0], read.rgb[19]), ([0; 3], [255; 3]));
    }

    #[test]
    fn what_is_no_picture_is_refused() {
        assert!(load_image_bytes(b"not a picture", "a").unwrap_err().contains("unknown image format"));
        let tiny = encoded(&DynamicImage::ImageRgba8(picture(8, 30)), ImageFormat::Png);
        assert_eq!(load_image_bytes(&tiny, "a").unwrap_err(), "The image is too small to hold a spectrum.");
        let whole = encoded(&DynamicImage::ImageRgba8(picture(40, 30)), ImageFormat::Png);
        assert!(load_image_bytes(&whole[..60], "a").is_err());
        assert!(is_image_path("A.PNG") && !is_image_path("a.fit"));
        assert!(SourceImage::from_rgba(20, 20, &[0; 5], "a").is_err());
    }
}
