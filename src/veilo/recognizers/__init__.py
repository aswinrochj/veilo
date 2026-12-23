"""One recognizer per kind of Indian personal data."""

from veilo.config import VeiloConfig
from veilo.recognizers.aadhaar import AadhaarRecognizer
from veilo.recognizers.base import VeiloRecognizer
from veilo.recognizers.gstin import GstinRecognizer
from veilo.recognizers.ifsc import IfscRecognizer
from veilo.recognizers.mobile import MobileRecognizer
from veilo.recognizers.pan import PanRecognizer
from veilo.recognizers.pincode import PincodeRecognizer
from veilo.recognizers.upi import UpiRecognizer

ALL_RECOGNIZERS: tuple[type[VeiloRecognizer], ...] = (
    AadhaarRecognizer,
    PanRecognizer,
    GstinRecognizer,
    UpiRecognizer,
    IfscRecognizer,
    MobileRecognizer,
    PincodeRecognizer,
)


def build_recognizers(config: VeiloConfig) -> list[VeiloRecognizer]:
    return [recognizer(config) for recognizer in ALL_RECOGNIZERS]
