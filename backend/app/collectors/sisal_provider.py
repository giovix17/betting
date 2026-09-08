from app.collectors.base import OddsProvider

class SisalOddsProvider(OddsProvider):
    def get_odds(self, match_id: int):
        # TODO: implement real API call
        raise NotImplementedError("Sisal API not implemented yet")