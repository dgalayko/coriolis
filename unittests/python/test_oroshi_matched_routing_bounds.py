#!/usr/bin/env python3
"""Regression tests for the bounding box of eliminated matching tracks."""
import unittest
from collections import OrderedDict
from coriolis.Hurricane import DataBase, Technology

db = DataBase.getDB() or DataBase.create()
if db.getTechnology() is None:
    Technology.create(db, 'SyntheticCapacitorRouting')
from coriolis.oroshi.capacitorrouted import RoutMatchedCapacitor


class MatchedRoutingBoundsTests(unittest.TestCase):
    def bounds(self, tracks):
        return RoutMatchedCapacitor._legacyRoutingXBounds(tracks, 0, 100, 5)

    def test_existing_edge_tracks(self):
        tracks = [OrderedDict([('t0', -20), ('b0', -10)]),
                  OrderedDict([('t1', 110), ('b1', 120)])]
        self.assertEqual(self.bounds(tracks), (-25, 125))

    def test_eliminated_left_track(self):
        self.assertEqual(self.bounds([{'t0': None, 'b1': -12}, {'b0': 120}]),
                         (-17, 125))

    def test_eliminated_right_track(self):
        self.assertEqual(self.bounds([{'t0': -20}, {'t1': 114, 'b1': None}]),
                         (-25, 119))

    def test_empty_edges_and_internal_tracks(self):
        self.assertEqual(self.bounds([{}, {'t1': -3, 'b1': 105}, {}]),
                         (-8, 110))

    def test_preserve_matrix_when_tracks_inside(self):
        self.assertEqual(self.bounds([{'t0': None, 'b1': 15},
                                      {'t1': 90, 'b0': None}]), (-5, 105))

    def test_arbitrary_key_order(self):
        self.assertEqual(self.bounds([{'z': 80, 'a': -20}, {'w': 120, 'n': 10}]),
                         (-25, 125))

    def test_zero_is_valid_coordinate(self):
        self.assertEqual(RoutMatchedCapacitor._legacyRoutingXBounds(
            [{'first': 0, 'second': 100}], 5, 95, 5), (-5, 105))

    def test_all_tracks_eliminated(self):
        self.assertEqual(self.bounds([{'a': None}, {'b': None}]), (-5, 105))

    def test_empty_track_collection(self):
        self.assertEqual(self.bounds([]), (-5, 105))


if __name__ == '__main__':
    unittest.main()
