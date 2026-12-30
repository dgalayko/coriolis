#!/usr/bin/env python3
"""Regression tests for shared matched-capacitor junction planning.

All layers and dimensions are synthetic. No proprietary PDK is required.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from coriolis.Hurricane import BasicLayer, DataBase, DbU, Technology

db = DataBase.getDB() or DataBase.create()
tech = Technology.create(db, 'SyntheticCapacitorJunctions')
DbU.setPrecision(2)
DbU.setPhysicalsPerGrid(0.01, DbU.UnitPowerMicro)
grid = DbU.fromGrid(1.0)

from coriolis.oroshi import capacitorrouted
from coriolis.oroshi.capacitorrouted import RoutMatchedCapacitor


def coord(*values):
    return tuple(value * grid for value in values)


def layer(name):
    return BasicLayer.create(tech, name, BasicLayer.Material(BasicLayer.Material.other))


horizontal = layer('branch')
vertical = layer('trunk')
access = layer('access')
upper = layer('electrode_upper')
lower = layer('electrode_lower')
source_cut = layer('access_via')
target_cut = layer('trunk_via')

for cut, stripe in ((source_cut, access), (target_cut, vertical)):
    tech.addPhysicalRule('minWidth', str(cut.getName()), 'fixture').addValue(6 * grid, 0)
    tech.addPhysicalRule('minSpacing', str(cut.getName()), 'fixture').addValue(3 * grid, 0)
    rule = tech.addPhysicalRule('minEnclosure', str(stripe.getName()),
                                str(cut.getName()), 'fixture')
    rule.addValue(2 * grid, 0)
    # Distinct and directional enclosure on the branch.
    rule = tech.addPhysicalRule('minEnclosure', str(horizontal.getName()),
                                str(cut.getName()), 'fixture')
    rule.addValue(3 * grid, 4 * grid, 0)


class CapacitorJunctionTests(unittest.TestCase):
    def setUp(self):
        self.router = RoutMatchedCapacitor.__new__(RoutMatchedCapacitor)
        self.router.hRoutingLayer_width = 14 * grid

    def test_asymmetric_enclosure_extends_branch_past_track(self):
        _, cuts, landing = self.router._planJunction(
            target_cut, horizontal, vertical, coord(100, 0, 110, 100), 40 * grid)
        self.assertEqual(cuts, [coord(102, 37, 108, 43)])
        self.assertEqual(landing, coord(98, 33, 112, 47))

    def test_multiple_cuts_grid_spacing_and_enclosure(self):
        _, cuts, landing = self.router._planJunction(
            target_cut, horizontal, vertical, coord(100, 0, 123, 100), 40 * grid)
        self.assertEqual(len(cuts), 2)
        self.assertGreaterEqual(cuts[0][0], 102 * grid)
        self.assertLessEqual(cuts[-1][2], 121 * grid)
        self.assertEqual(cuts[1][0] - cuts[0][2], 3 * grid)
        self.assertTrue(all(v % grid == 0 for box in cuts for v in box))
        self.assertEqual(landing[0], cuts[0][0] - 4 * grid)
        self.assertEqual(landing[2], cuts[-1][2] + 4 * grid)

    def test_impossible_access_is_rejected(self):
        for stripe, message in ((coord(100, 0, 109, 100), 'too narrow'),
                                (coord(100, 38, 110, 42), 'too short')):
            with self.subTest(stripe=stripe), self.assertRaisesRegex(ValueError, message):
                self.router._planJunction(target_cut, horizontal, vertical, stripe, 40 * grid)

    def configure_branch_fixture(self, direct_lower=False, contextual=False):
        r = self.router
        r.matrixDim = {'rows': 1, 'columns': 1}
        r.matchingScheme = [[0]]
        r.capacitor = [[object()]]
        r.nets = [('upper_net', 'lower_net')]
        r.hRoutingLayerYCenter = {'topPlate': [[40 * grid]], 'bottomPlate': [[60 * grid]]}
        r.vRoutingTrack_width = 10 * grid
        r.minEnclosure_vRoutingTrackCut = 2 * grid
        r.vRTInstance = SimpleNamespace(getVTrackYMin=lambda: 0,
                                         getVTrackYMax=lambda: 100 * grid)
        r.__computeConnections__ = lambda *args: {
            plate: dict(source=20 * grid, target=110 * grid, trackCenter=105 * grid)
            for plate in ('topPlate', 'bottomPlate')}
        r._plateAccessBox = lambda *args: coord(20, 0, 30, 100)
        r._needsBottomCutPlacement = lambda: contextual
        # The lower electrode may itself be on the branch layer (MIM)
        # or require an access via just like the upper electrode (PIP).
        r.getLayers = lambda: dict(topPlateLayer=upper,
                                   bottomPlateLayer=horizontal if direct_lower else lower,
                                   topPlateRLayer=access,
                                   bottomPlateRLayer=vertical if direct_lower else access,
                                   routingCutLayer=source_cut)
        r.setLayers = lambda: dict(verticalRoutingLayer=vertical,
                                   cut_hRoutingLayer_vRoutingTracks=target_cut)

    def test_both_electrodes_on_distinct_layers_need_source_vias(self):
        self.configure_branch_fixture()
        with patch.object(capacitorrouted, 'Horizontal') as drawing:
            self.router.drawHRLayers(horizontal)
        plans = self.router._branchJunctions
        self.assertEqual(len(plans), 2)
        for net, x, y, source, target, special in plans:
            self.assertIsNotNone(source)
            self.assertIsNotNone(target)
            self.assertFalse(special)
        self.assertEqual([call.args[-2:] for call in drawing.create.call_args_list],
                         [coord(18, 112), coord(18, 112)])
        with patch.object(self.router, '_drawJunction') as draw:
            self.router.drawCuts_stretchedTopPlate(source_cut)
        self.assertEqual([call.args[0] for call in draw.call_args_list],
                         ['upper_net', 'lower_net'])
        self.assertTrue(all(call.args[1] is not None for call in draw.call_args_list))

    def test_electrode_already_on_branch_needs_no_source_via(self):
        self.configure_branch_fixture(direct_lower=True)
        with patch.object(capacitorrouted, 'Horizontal') as drawing:
            self.router.drawHRLayers(horizontal)
        top, bottom = self.router._branchJunctions
        self.assertIsNotNone(top[3])
        self.assertIsNone(bottom[3])
        self.assertIsNotNone(bottom[4])
        self.assertEqual(drawing.create.call_args_list[-1].args[-2:], coord(20, 112))

    def test_contextual_bottom_target_delegated_to_existing_solver(self):
        self.configure_branch_fixture(direct_lower=True, contextual=True)
        with patch.object(capacitorrouted, 'Horizontal'):
            self.router.drawHRLayers(horizontal)
        self.assertTrue(self.router._branchJunctions[-1][-1])
        self.assertIsNone(self.router._branchJunctions[-1][4])
        with patch.object(self.router, '_drawJunction') as draw, \
             patch.object(self.router, '_placeBottomRoutingCuts') as place:
            self.router.drawCuts_vRoutingTrack_HRLayer(target_cut, 1, 0)
        self.assertEqual(draw.call_count, 1)
        place.assert_called_once_with(target_cut, [('lower_net', 105 * grid, 60 * grid)])


if __name__ == '__main__':
    unittest.main()
