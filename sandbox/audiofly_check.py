#!/usr/bin/env python3
"""AudioFly as its README runs it (200 steps, cfg 3.5, the full 10 s it always makes), for listening: its own example,
everyday sounds and the Brickmello sounds worded as one sound and then silence. Files are kept raw (no cut, no gain).

    ~/.local/opt/audiofly/.venv/bin/python -I sandbox/audiofly_check.py OUT_DIR
"""
import functools, json, os, sys, time

AF = os.path.expanduser("~/.local/opt/audiofly/src")
PROMPTS = [
    ("readme-wind", "Fierce winds howl through the valley"),
    ("dog-barks", "A dog barks twice"),
    ("rain-roof", "Rain falls on a tin roof"),
    ("knock-once", "A single soft knock on a wooden block, then silence"),
    ("coin-once", "A single small metallic coin clink, then silence"),
    ("bell-fanfare", "A short cheerful fanfare played on small bells and a marimba, rising, then silence"),
    ("cartoon-boom", "A single round cartoon boom, then silence"),
    ("whistle-ghost", "A soft airy whistle going oooo, then silence"),
]


def main():
    out = os.path.abspath(sys.argv[1])
    os.makedirs(out, exist_ok=True)
    import torch, yaml
    torch.load = functools.partial(torch.load, weights_only=True)
    sys.path.insert(0, AF)
    os.chdir(AF)
    from ldm.utils.util import instantiate_from_config
    cfg = yaml.load(open("config/config.yaml"), Loader=yaml.FullLoader)
    model = instantiate_from_config(cfg["model"])
    state = torch.load("models/ldm/model.ckpt", map_location="cpu")
    model.load_state_dict(state.get("state_dict", state), strict=False)
    model = model.eval().cuda()
    made = []
    for name, text in PROMPTS:
        torch.manual_seed(7)
        t = time.time()
        with torch.no_grad():
            model.generate_sample(textlist=[text], name=name, cfg=3.5, ddim_steps=200, outputdir=out)
        made.append({"name": name, "prompt": text, "seconds": round(time.time() - t, 1)})
        print(made[-1], flush=True)
    json.dump(made, open(os.path.join(out, "made.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
