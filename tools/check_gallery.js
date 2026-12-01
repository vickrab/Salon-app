async page => {
  if (!page.url().endsWith('/ui-preview.html'))
    throw new Error('Buka galeri docs/ui-preview.html terlebih dahulu.');
  await page.waitForFunction(() => [...document.images].every(img => img.complete && img.naturalWidth > 0));
  const count = await page.locator('img').count();
  if (count !== 22) throw new Error(`Seharusnya ada 22 screenshot, ditemukan ${count}.`);
  for (const width of [1440, 1000, 390]) {
    await page.setViewportSize({width, height: 900});
    const result = await page.evaluate(() => ({
      fits: document.documentElement.scrollWidth <= innerWidth,
      labeled: [...document.images].every(img => img.alt.trim()),
      loaded: [...document.images].every(img => img.complete && img.naturalWidth > 0)
    }));
    if (!result.fits || !result.labeled || !result.loaded)
      throw new Error(`Galeri gagal pada lebar ${width}: ${JSON.stringify(result)}`);
    console.log(`PASS: gallery ${width}px, ${count} screenshots loaded and labeled`);
  }
  await page.setViewportSize({width: 1440, height: 1000});
  return {status: 'passed', widths: [1440, 1000, 390], screenshots: count};
}
