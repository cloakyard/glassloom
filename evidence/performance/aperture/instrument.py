"""Instrument a disposable copy of the Aperture example. Record counters only."""
import sys
source = sys.stdin.read()
anchor = "        if let Some((start, from)) = self.playback {"
assert source.count(anchor) == 1
print(source.replace(anchor, '''
        // Keep the renderer, decoder, controls and timer intact. Record one
        // row per actual Render invocation after the source selection.
        if let Some(movie) = &self.surf {
            let us = movie.started.elapsed().as_micros();
            println!("study {us} {} {} {} {} {}", movie.presented, self.settings.material,
                     u8::from(self.playback.is_some()), u8::from(w.is_window_active()), w.scale_factor());
            if us >= 8_000_000 { cx.quit(); }
        }
''' + anchor))
