"""Synthetic development cases. Support coordinates count files and lines from zero."""


def _weaving(weft, inspection):
    return [
        """The wharf at Veylin Fold still has the steep timber ramp that carriers once used to roll bales of raw flax from the canal boats into the long brick sorting house.
All the linen yarn sold under the name Briar Sound was spun by Lethmere Mill, including the undyed skeins that went straight to the weaving schools on the coast.
The sorting house now holds a collection of sample books in which visitors can trace the changes in the colour of the local flax harvest over nearly a century.""",
        """Orven Wick Mill spun the entire run of Briar Shoal linen yarn on a bank of narrow frames in the oldest part of the works, behind the cottage where the apprentices lived.
The first delivery of Briar Shoal went to a group of sailmakers who wanted a strong thread that would take a deep blue dye without losing its distinctive sheen.
Several unused cones from that delivery appeared in a display about the sail trade at the inaugural Veylin Fold textile fair alongside a model of a coastal freight boat.""",
        """Visitors to the third Veylin Fold textile fair chose the linen wall hanging Low Water at Lorn as the winner of the public ballot after a close contest with a set of wool curtains.
The weaver used Briar Shoal for the warp of Low Water at Lorn and a much finer linen called Fen Ripple for the weft to bring out the sharp edges of the little boats.
The public ballot took place in the north gallery where a row of wide windows gave a particularly clear view of the small knots used to suggest reflections on the water.""",
        """The second Veylin Fold textile fair ended with the presentation of the Tern Medal to a wall hanging called The Sounding Line, a view of the old canal from the bridge at dusk.
A strip of fabric woven from Briar Sound hung beside The Sounding Line to show how a change of tension could alter the apparent colour of a row of otherwise identical threads.
The medal itself was a disc of hammered copper with the outline of a diving bird cut through the centre and the year of the exhibition engraved in tiny figures along the rim.""",
        f"""The linen wall hanging Soundings at Lorn was woven in two sections on a loom so narrow that the weaver had to join the halves along the line of the central pier.
{weft}
A series of photographs taken before Soundings at Lorn left the studio shows how the weaver hid the join under a thin strip of raised embroidery in the shape of a mooring rope.""",
        """At the third Veylin Fold textile fair the Tern Medal jury also gave a special commendation to a group of apprentices for their scale model of the spinning room at Lethmere Mill.
The tiny skeins on the model frames were wound by hand from scraps of Briar Shoal left over from a class on making tassels for the corners of embroidered tablecloths.
The apprentices spent much of the final afternoon explaining to visitors how the drive belts carried power from a single overhead shaft to each of the little wooden frames.""",
        """The dyers at Drelwick Mill finished every skein of Briar Sound destined for the export trade in a pair of shallow vats lined with pale tiles to help the workers judge the colour.
Drelwick Mill also spun the full production run of Fen Ripple, a fine linen yarn favoured by weavers who wanted a light weft for the tightly packed borders of their work.
A ledger rescued from the dyer's office lists samples sent to the organisers of the third Veylin Fold textile fair with a request to keep the brighter shades out of direct sunlight.""",
        f"""Before the touring exhibition opened in the town of Elver Ness, two conservators spent a week inspecting the textiles under magnification and making diagrams of the weave.
{inspection}
The conservators recommended a separate padded roller for each wall hanging after finding that the raised seams on the larger works left shallow dents in the softer cloth.""",
        """A small study for Soundings at Lorn survives in the teaching collection at the Orven Wick weaving school together with a bundle of letters about the cost of furnishing the new hall.
Both the warp and the weft of the study were made from Fen Ripple linen yarn left on the school loom after a demonstration of techniques for weaving a reversible border.
The study shows a much longer pier than the finished wall hanging and includes a cluster of fishing huts that disappeared from the design when the weaver moved the horizon up.""",
        """The organisers of the third Veylin Fold textile fair invited a panel of five working weavers to judge the entries in the main exhibition during the morning before the doors opened.
The sole winner of the Tern Medal at the third Veylin Fold textile fair was the wall hanging Soundings at Lorn, which the jury praised for the depth of its harbour scene.
A local boatbuilder lent the organisers a brass bell to ring at the close of the ceremony in memory of the canal crews who brought the first consignments of flax to the town.""",
    ]


def _radio():
    return [
        """The first broadcast of the radio play A Map of Ashes went out from the upper studio at Pellin Quay during the winter season when thick rugs covered the windows to keep out the wind.
For the interval of the radio premiere of A Map of Ashes, the producer chose a recorded feature called The Borrowed Bell about a village that shared a single bell between a schoolhouse and a ferry landing.
The sound engineer marked the change from the feature back to the live play with a few seconds of footsteps on gravel recorded in the courtyard below the studio stairs.""",
        """A Map of Embers began as a stage adaptation of the novel Winter at Falwen and reached the radio after a producer heard the touring company perform in the assembly rooms at Pellin Quay.
The interval feature for the first radio broadcast of A Map of Embers was The Broken Bell, a portrait of a clockmaker whose workshop overlooked the roofs of the old market district.
The original broadcast of The Broken Bell ran for eighteen minutes including a short piece of music played on a set of small bells that the clockmaker kept on a shelf above the lathe.""",
        """The touring company returned to Pellin Quay in the spring to record a second production of A Map of Ashes with a different cast and a score arranged for three woodwind players.
The interval feature for the second production was The Bell at Falwen, an account of the annual walk along the cliff path to a deserted signal station above the mouth of the river.
The Bell at Falwen ran for twelve minutes and ended with a recording of the wind passing through a gap in the stone wall where the signal keeper used to hang a heavy iron gate.""",
        """A collection of letters from the author of The Ash Orchard describes the long search for a publisher willing to print a foldout map of the imaginary valley where the novel takes place.
The illustrator based the bridges on sketches made during a walking tour of the Falwen hills and borrowed the shapes of the houses from a row of cottages near the wharf at Pellin Quay.
A later edition of The Ash Orchard included a short essay on the difficulty of conveying the geography of a familiar landscape to an audience listening to a play on the radio.""",
        """During the autumn book festival the library at Verrow Hill mounted an exhibition of scripts and studio photographs from the first decade of drama broadcasts from Pellin Quay.
The radio play A Map of Ashes was the only radio adaptation of the novel The Ash Orchard and preserved the unusual device of giving the river a speaking part in every act.
The actress who played the river kept a notebook of sounds heard on walks along the estuary and used a different rhythm for each of the four seasons covered by the story.""",
        """A new recording of the feature The Borrowed Bell was made for a festival of sound at Verrow Hill several years after the original broadcast from the studio at Pellin Quay.
The festival remake ran for twenty minutes and included an interview with the retired ferry operator who had taught generations of children to recognise the last crossing of the day.
The original producer lent the festival a set of photographs showing the wooden frame on wheels that allowed the villagers to move the bell from the landing to the school each morning.""",
        """Listeners who wrote to the studio after the premiere of A Map of Ashes were particularly curious about the strange hollow sound that accompanied the appearance of the river in the last act.
A demonstration recorded for the weekly programme Behind the Curtain lasted fourteen minutes and revealed that the effect came from rolling dried peas around the inside of a wooden bowl.
The presenter closed the programme by reading a letter from a carpenter who offered to make the studio a larger bowl in exchange for a pair of tickets to the next public recording.""",
        """The first radio adaptation of Winter at Falwen prompted a series of evening talks about the orchards that once lined the road between Verrow Hill and the fishing villages on the coast.
The opening talk in the series took its title from a chapter of the novel and ran for sixteen minutes with a brief pause halfway through for a recording of a horse pulling a loaded cart.
A teacher at the village school arranged for the children to draw maps of the old road from the descriptions in the talks and sent a selection of the drawings to the radio station.""",
        """The drama department at Pellin Quay once filled the interval of a play with a live relay from the market square where a brass band had gathered for the annual lighting of the lamps.
The relay lasted eleven and a half minutes before a sudden shower sent the musicians running for cover under the awning of a shop that sold secondhand books and sheet music.
A local newspaper printed a photograph of the conductor keeping time from the doorway of the shop while a studio assistant tried to shield the microphone with a folded coat.""",
        """When the archive at Pellin Quay acquired the original recordings of the winter interval features, the staff timed each item from the opening note to the end of the closing announcement.
The original broadcast of The Borrowed Bell ran for eleven minutes, including the short passage in which the schoolchildren sang the tune that marked the arrival of the first ferry.
A note on the recording box credits the village teacher with persuading the younger children to sing close to the microphone so that the sound of the water would carry less clearly.""",
    ]


def cases():
    """Yield independent records, with only the incompatible lines marked for a dispute."""
    question = (
        "Which mill spun the linen yarn used for the weft of the wall hanging "
        "that won the Tern Medal at the third Veylin Fold textile fair?"
    )
    thread = (
        "The entire weft of the finished wall hanging Soundings at Lorn consists of "
        "{} linen yarn, with no variation in the weight or twist of the thread between the two sections."
    )
    inspection = (
        "The inspection of the finished wall hanging Soundings at Lorn revealed a row of "
        "tiny loops along the lower edge where the cloth had once been attached to a wooden rail."
    )
    for name, weft, report, answer, outcome in [
        ("weave", thread.format("Briar Sound"), inspection, "Lethmere Mill", "complete"),
        ("weave_changed", thread.format("Briar Shoal"), inspection, "Orven Wick Mill", "complete"),
        (
            "weave_missing",
            thread.format("Briar Sound").replace("weft", "warp"),
            inspection,
            None,
            "missing",
        ),
        (
            "weave_disputed",
            thread.format("Briar Sound"),
            "The entire weft of the finished wall hanging Soundings at Lorn is made from Briar Shoal "
            "linen yarn, as the inspection team established by examining fibres from both sections.",
            None,
            "disputed",
        ),
    ]:
        support = []
        if outcome == "complete":
            support = [[9, 1], [4, 1], [0, 1] if name == "weave" else [1, 0]]
        elif outcome == "disputed":
            support = [[4, 1], [7, 1]]
        yield dict(
            name=name,
            question=question,
            documents=_weaving(weft, report),
            answer=answer,
            support=support,
            outcome=outcome,
        )

    yield dict(
        name="radio",
        question=(
            "How long did the original broadcast of the interval feature chosen for the "
            "premiere of the radio adaptation of The Ash Orchard run?"
        ),
        documents=_radio(),
        answer="eleven minutes",
        support=[[4, 1], [0, 1], [9, 1]],
        outcome="complete",
    )
