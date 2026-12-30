"""Optional acoustic confirmation for ambiguous wake phrases. No audio uploaded."""
from pathlib import Path
from tools.archive_pack import VerifiedPack
from tools.fetch_models import model_directory

PACK = "sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20"
ENC = "encoder-epoch-13-avg-2-chunk-16-left-64.onnx"
DEC = "decoder-epoch-13-avg-2-chunk-16-left-64.onnx"
JOIN = "joiner-epoch-13-avg-2-chunk-16-left-64.onnx"
MODEL = VerifiedPack(
    PACK,
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/{PACK}.tar.bz2",
    32885699, "68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6",
    {
        ENC: (11976272, "540ff509ed89bd22afe04bf7049a54bb1c95c6d8a18742ea9691910cdb5f859e"),
        DEC: (759829, "63a22dd60f40fff082ac3e09afa507f6787da36df76ded2fbe145fa233e22c21"),
        JOIN: (338154, "76f7a24ed0c08633af14b2ee377f747af880d3b65eeba2cd3f31f3380fb73e8d"),
        "tokens.txt": (1928, "2d3f32311f9b692b964da3c90e830258d3e78e013cb0c992dbfb15cd5a1a71b0"),
    })


def directory(root: Path | None = None):
    return (root or model_directory()) / "wake"


if __name__ == "__main__":
    MODEL.install(directory())
    print("Acoustic wake model verified.")
